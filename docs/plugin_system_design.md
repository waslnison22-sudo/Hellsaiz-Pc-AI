# HUD FX plugin layer: design contract (API v1)

Дата: 08.12.2026 · Версия API: **1** (`PLUGIN_API_VERSION`, заморожен) · Код:
`src/hellsaiz_pc_ai/plugins/`

Документ фиксирует контракт, который реализуют ядро и плагины. Он же — входная
точка для любого, кто будет писать второй плагин.

## 1. Из чего состоит слой

```
src/hellsaiz_pc_ai/plugins/
├── api.py           PluginBase, PluginContext, Permission, EffectProfile, ошибки   (без Qt)
├── manifest.py      plugin.json: схема, лимиты, path-traversal                     (без Qt)
├── loader.py        обнаружение, жизненный цикл, изоляция ошибок, состояние        (без Qt)
└── hud_fx/          встроенный плагин
    ├── plugin.json  манифест (slug hud-fx, api_version 1)
    ├── plugin.py    точка входа HudFxPlugin                                      (без Qt на импорте)
    ├── scheduler.py реестр эффектов, профили, отмена                             (без Qt)
    ├── driver.py    реальные анимации Qt, общий heartbeat                          (Qt)
    ├── service.py   провайдер для app.fx_bridge: переходы, ховер, reveal           (Qt)
    └── toast.py     очередь тостов                                                 (Qt)
```

Ядро общается с эффект-слоем только через `src/hellsaiz_pc_ai/app/fx_bridge.py`
(без Qt): страницы просят «покажи/анимируй», провайдер решает как. Плагин-слой
общается с приложением через фасады `PluginContext`.

## 2. `PluginBase` — контракт

```python
class PluginBase:
    manifest: PluginManifest   # заполняется хостом до on_load
    slug: str

    def on_load(self, ctx: PluginContext) -> None: ...   # регистрация хуков
    def on_enable(self) -> None: ...                     # включение без перезапуска
    def on_disable(self) -> None: ...                    # полный откат
    def on_unload(self) -> None: ...                     # выгрузка
    def shutdown(self) -> None: ...                      # перед закрытием приложения

    def settings_schema(self) -> Mapping[str, Any]: ...  # декларативные настройки
    def settings_snapshot(self) -> dict[str, Any]: ...   # для панели
    def apply_setting(self, name: str, value: Any) -> bool: ...
    def describe(self) -> str: ...
```

Правила:

- исключение в `on_load` — плагин не загружен, приложение живо;
- исключение в `on_enable` — плагин остаётся выключенным, в панели пишется причина;
- **3 ошибки подряд в одном хуке** — принудительное отключение до следующего
  запуска (`MAX_CONSECUTIVE_ERRORS`), состояние пишется в `plugins.json`;
- `on_disable` обязан вернуть интерфейс в исходное состояние: снять эффекты,
  остановить таймеры, отписаться от сигналов.

## 3. `PluginContext` — фасад, не god-object

| Поле | Что даёт | Ограничение |
|---|---|---|
| `slug`, `plugin_dir` | идентификация | только чтение |
| `logger` | `logging.getLogger("plugin.<slug>")`, префикс `[plugin:<slug>]` в общий ротируемый лог | — |
| `storage: PluginStorage` | `<plugin-dir>/data/` | запись только при `data_write`; `safe_child` не выпускает из каталога |
| `permissions: frozenset[Permission]` | `has()` / `require()` | пингуется манифестом |
| `theme` | `tokens()`, `token(name)`, `subscribe()` | только чтение токенов, цветов не задаёт |
| `scheduler` | реестр длительностей, `begin`, `cancel_context` | появляется после HUD FX |
| `pages` | `keys()`, `host(key)`, `effect_host(key)`, `current_key()`, `window()`, `subscribe()` | выдаётся только с `ui_effects` |
| `events` | `subscribe(name, cb)` — `page_changed`, `chat_status`, `theme_changed` | слушает, не модифицирует |
| `settings` | состояние из `plugins.json` | только чтение |
| `shared` | общий словарь сервисов между плагинами | например `scheduler` от HUD FX |
| `contributions` | добавить команду в палитру `Ctrl+K` | только `PaletteContribution`, ≤20 записей, id с префиксом слага |
| `app_version` | версия приложения | для `min_app_version` |

### Команды в палитре от плагинов

Плагин может добавить свои команды в палитру, не получая доступа к её виджетам:

```python
from hellsaiz_pc_ai.plugins.api import PaletteContribution

def on_load(self, ctx):
    ctx.contributions.add_palette_action(
        PaletteContribution(
            "Проверить тост HUD FX",
            "Показать тестовый тост в углу",
            action_id="test-toast",
            run=lambda: fx_bridge.notify("готово", level="ok"),
        )
    )
```

Правила: заголовок 1–80 символов, подзаголовок ≤160, `run` обязателен и вызываем,
id приводится к безопасному виду и получает префикс `<slug>:` (два плагина не
столкнутся), дубликаты по id отбрасываются, не больше 20 записей на плагин.
Рантайм агрегирует записи по слагам, а приложение оборачивает сборку списка в
защиту — сломанный плагин не ломает палитру.

Доступа к произвольным виджетам, окну приложения как таковому и к бизнес-логике
у плагина нет: только именованные хосты страниц.

## 4. Манифест `plugin.json`

```json
{
  "slug": "hud-fx",
  "name": "HUD FX",
  "version": "1.0.0",
  "api_version": 1,
  "entry": "plugin",
  "permissions": ["ui_effects", "data_write"],
  "min_app_version": "1.0.0",
  "description": "Анимации и визуальные эффекты интерфейса"
}
```

| Поле | Правило |
|---|---|
| `slug` | `^[a-z0-9][a-z0-9-]{0,63}$`, каталог пользовательского плагина = slug; встроенный пакет может использовать `_` вместо `-` |
| `version`, `min_app_version` | `MAJOR.MINOR.PATCH`(-suffix) |
| `api_version` | целое, строго равно `PLUGIN_API_VERSION` (1); иначе плагин помечается «несовместим» и **не импортируется** |
| `entry` | dotted python-модуль внутри каталога плагина |
| `permissions` | только из перечисления, дубликаты схлопываются |
| `name`, `description` | лимиты 80 / 512 символов |

Валидация: неизвестные поля запрещены, отсутствующие обязательные — ошибка,
`..`, абсолютные пути и NUL-байты в путях запрещены, размер манифеста ≤ 64 КиБ.
Ошибка манифеста не мешает остальным плагинам и не мешает приложению.

## 5. Разрешения

| Permission | Что включает |
|---|---|
| `ui_effects` | доступ к `pages` (хосты страниц), эффектам и провайдеру |
| `data_write` | запись в `<plugin-dir>/data/` |
| `network` | зарезервировано; сетевого фасада в v1 нет |
| `companion` | зарезервировано под эффекты компаньона |
| `hotkeys` | зарезервировано под собственные хоткеи |

## 6. Хранилище состояния

- `%LOCALAPPDATA%\HellsaizPC_AI\plugins.json` — включён/выключен и причина
  отключения, `schema_version: 1`, атомарная запись (`.tmp` + `replace`);
- `%LOCALAPPDATA%\HellsaizPC_AI\plugins\<slug>\` — пользовательские плагины;
- `<plugin-dir>/data/settings.json` — настройки конкретного плагина (профиль HUD FX).

## 7. Шедулер анимаций (HUD FX)

- **Реестр**: имя эффекта → `(base_ms, easing, context, tick)`. База — 120/180/260 мс
  из `app/motion.py`; `tests/test_fx_scheduler.py` сверяет числа с исходником.
- **Один владелец на ключ**: `begin(key, effect)` отменяет предыдущую анимацию того
  же ключа (reason `replaced`) и сообщает драйверу — старый Qt-объект не доживает
  до своего конца.
- **Контекст**: `page:<key>`, `overlay`, `toast`, `hover`, `layout`, `chat`, `player`.
  Смена страницы отменяет все `page:*`, кроме входящей, и переводит виджеты в
  конечное состояние.
- **Профили**: `off` (0 мс, всё мгновенно), `subtle` (×0,65), `standard` (×1,0),
  `rich` (×1,35). `HELLSAIZ_FX_PROFILE` перекрывает настройку для кадров/стресса.
- **Reduce motion**: `app.fx_bridge.reduce_motion()` объединяет провайдера, env
  (`HELLSAIZ_REDUCE_MOTION=1`) и системный `styleHints().reduceMotion()`; при
  включении эффективный профиль — `off`, выбранный пользователем сохраняется.
- **Heartbeat**: один `QTimer` 16 мс на приложение, подписки с индивидуальным
  интервалом (60 мс пульс, 40 мс шиммер, 90 мс эквалайзер). Таймер останавливается,
  когда подписок не осталось, и в `shutdown()`.

## 8. Правила эффектов (закреплены тестами)

1. Страница с дочерними эффектами (`has_child_effects`) **не фейдится** — мгновенная
   смена. Проверка одна, в `HudFxService.page_enter`; `tests/test_hud_fx_driver.py`
   создаёт страницу с `QGraphicsDropShadowEffect` и проверяет 0 предупреждений
   «Painter not active».
2. Эффект-объект удаляется отложенно (`QTimer.singleShot(0)`), никогда из своего же
   callback — иначе Qt use-after-free.
3. Только `Property`/`QPropertyAnimation`/`QVariantAnimation`, никакого `sleep` в UI.
4. `update(rect)` для самописной отрисовки.
5. Таймеры не тикают у скрытых виджетов (`showEvent`/`hideEvent`).
6. Все цвета — из токенов (`hud2/tokens.py` через `ctx.theme`), не из литералов.

## 9. Панель «Плагины» в настройках

Настройки → Плагины: список (имя, версия, состояние, причина, права, источник),
переключатель в один клик без перезапуска, кнопка «Открыть папку плагинов»,
секция HUD FX (профиль `off/subtle/standard/rich`, действующая длительность
перехода, кнопка проверки тоста). Данные для панели — только plain dict из
`PluginHost.rows()`; плагинный код в панели не исполняется.

## 10. Безопасность и голова: почему Python-плагины допустимы

`copilot-instructions.md` фиксирует «Plugins v1 are declarative only» — это
правило про **содержимое** (workflow-графы, инструменты, конфигурация), а не про
UI-расширения. Владелец отдельно заказал плагинный слой с Python-контрактом
(`PluginBase`), и слой соблюдает дух правила:

- никакого скачивания или установки кода из сети — только локальные каталоги;
- `entry` ограничен каталогом плагина (`safe_child`, проверка на импорте);
- манифест fail-closed: неизвестные поля/права/версии API отклоняются;
- в коде плагинного слоя нет `eval`, `exec`, `subprocess`, `shell=True`
  (`tests/test_plugin_contract.py` это сканирует);
- у контекста нет сетевого фасада, нет доступа к процессам/шеллу, нет записи вне
  `<plugin-dir>/data/`;
- каждая ошибка плагина изолирована, 3 подряд — принудительное отключение.

## 11. Headless-правила

`api.py`, `manifest.py`, `loader.py`, `hud_fx/scheduler.py`, `hud_fx/plugin.py`,
`hud_fx/__init__.py` и `app/fx_bridge.py` импортируются **без PySide6**.
Qt подтягивается лениво: `plugin.on_load` импортирует `driver`/`service`/`toast`.
`tests/test_plugin_contract.py` проверяет это в отдельном процессе с
`sys.modules['PySide6'] = None` — тот же приём, что используют headless-джобы.

## 12. Как добавить второй плагин

1. Создать каталог `%LOCALAPPDATA%\HellsaizPC_AI\plugins\<slug>\`.
2. Положить `plugin.json` по схеме §4.
3. Положить `<entry>.py` с классом-наследником `PluginBase` (или атрибутом
   `PLUGIN`).
4. В `on_load` получить `ctx`, в `on_enable` повесить эффекты через
   `ctx.pages.effect_host(...)` / `ctx.scheduler`, в `on_disable` — снять всё.
5. Перезапустить приложение: плагин появится в «Настройки → Плагины», включается
   без перезапуска в дальнейшем.

Проверка контракта: `python -m pytest tests/test_plugin_contract.py
tests/test_plugin_loader.py -q`.
