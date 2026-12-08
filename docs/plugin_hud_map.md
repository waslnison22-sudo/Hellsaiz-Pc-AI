# HUD FX map: where every effect lived, where it lives now

Дата: 08.12.2026 · База: `dev/bootstrap` @ 1.0.3 (HUD 3 glass) · Автор: dsh

Этот документ — карта эффект-слоя до рефакторинга и после. Он отвечает на два
вопроса: «где сейчас анимируется X» и «почему это переехало именно сюда».

## 1. Итоговая картина

| Слой | Было | Стало |
|---|---|---|
| Тайминги | 4 независимых словаря: `app/motion.py` (120/180/260), `app/hud2/motion.py` (140/200/320), `app/ui_fx.py` (120/80/160/1600/900), литералы `160/190` в `hud_components` | один реестр в `plugins/hud_fx/scheduler.py`, значения 120/180/260 мс, `app/motion.py` и `app/hud2/motion.py` читают его через `app.fx_bridge` |
| Анимации страниц | `HudShell.select` → `hud2.motion.enter` (opacity + сдвиг 8 px) **без проверки вложенных эффектов** → живой источник `QPainter: Painter not active` на странице чата | `HudShell.select` только публикует `page_changed`; HUD FX делает фейд **только** если у страницы нет дочерних эффектов, иначе мгновенная смена |
| Hover | `Card.hoverLevel` объявлен встроенным `property`, а не `QtCore.Property` → `QPropertyAnimation` не могла тронуть свойство (Qt писал warning на каждый hover) | `Card.hoverLevel` — настоящий `Property(float)`, анимация идёт через `fx_bridge.animate_property` с длительностью из реестра |
| Скелетоны | `SkeletonBlock` — собственный `QTimer(40 ms)` на каждый блок | фаза идёт от общего 60 Гц heartbeat планировщика; при `off`/reduce-motion — статичный плейсхолдер |
| Пульс плеера | `PulseCover` жил в `DashboardPage`, а страница **не подключена** к shell → эффект не видел пользователь | `hud2/widgets.PulseArt` в живой карточке «Музыка»: обложка из SMTC + гало доминирующего цвета, фаза от heartbeat |
| Эквалайзер чата | `_Wave` — свой `QTimer(90 ms)`, не останавливался при скрытии | heartbeat планировщика, старт/стоп в `showEvent`/`hideEvent`, `update(rect)` вместо `update()` |
| Появление окон | `command_palette` / `mini_ai` — `QGraphicsOpacityEffect` на translucent-окне, один раз за жизнь | `windowOpacity` через драйвер, каждый показ, без effect-объектов и без масок |
| Тосты | `chat_page.Toast` на странице, которую shell не показывает → недостижим; собственный `QPropertyAnimation` | `HUD FX ToastLayer`: очередь снизу-справа, авто-скрытие, не крадёт фокус/клики; fallback на старый `Toast`, если плагин выключен |
| Отключение | не предусмотрено | `on_disable` снимает провайдера, отменяет все анимации, возвращает конечные состояния, останавливает таймеры |

## 2. Инвентаризация: эффект → дом → новый дом

Бакеты из ТЗ: **A** переходы страниц · **B** hover/press · **C** скелетоны · **D**
пульс плеера · **E** эквалайзер/статус чата · **F** появление окон · **G** фокус ·
**H** тосты · **I** прочее.

### A. Переходы страниц
| Место | Что было | Куда переехало |
|---|---|---|
| `app/hud2/shell.py:277` | `motion.enter(page)` на каждый переход | удалено; `select()` публикует `page_changed` |
| `app/hud2/motion.py:33-75` | `fade()` + `enter()`: эффект на страницу без проверки теней | `fx_bridge.fade` → `HudFxService.page_enter` с правилом `has_child_effects` |
| `app/hud_components.py:150-206` | `PageFader` + `fade_in` (160 мс), orphaned после переезда на `HudShell` | `fade_in` делегирует в `fx_bridge`, собственного эффекта больше не создаёт |
| `app/hud2/motion.py:78-89` | `animate_width` — анимация `maximumWidth` не могла сжать `setFixedWidth` сайдбар | `fx_bridge.animate_value` анимирует `setFixedWidth`, конечное состояние фиксируется |

### B. Hover / press
| Место | Что было | Куда переехало |
|---|---|---|
| `app/hud2/widgets.py:98-118` | `QPropertyAnimation(b"hoverLevel")` на встроенном `property` (не работало) | `Property(float, …)` + `fx_bridge.animate_property`, эффекты `hover.in`/`hover.out` |
| `app/ui_fx.py:52-143` | `ButtonFx` с длительностями 120/80 мс из литералов | те же классы, но длительность спрашивает у реестра (`hover.in`, `press`), fallback — прежние константы |
| `app/hud2/style.py` QSS `:hover` | мгновенные состояния (QSS не умеет анимировать) | оставлено как есть — это конечное состояние, дублирования нет |

### C. Скелетоны
| Место | Что было | Куда переехало |
|---|---|---|
| `app/skeleton.py:19-72` | `QTimer(40 ms)` внутри каждого блока | `fx_bridge.tick_subscribe("skeleton:<id>", …)`, один heartbeat на приложение |
| `app/skeleton.py:75-98` | `SkeletonLines` — не использовался | остаётся публичным API плагина |
| `app/hud2/pages/home.py` | погода показывала только текст «загружаю…» | `SkeletonBlock` в карточке погоды, `set_weather_loading()` управляет видимостью и шиммером |

### D. Пульс плеера
| Место | Что было | Куда переехало |
|---|---|---|
| `app/dashboard_page.py:240-342` | `PulseCover` + `_pulse_timer(60 ms)` на **неподключённой** странице | `hud2/widgets.PulseArt` в живой карточке музыки, фаза от heartbeat, `off` → статичная обложка |
| `app/dashboard_page.py:862-935` | `_set_pulse_playing`/`_advance_pulse` | больше не используется живым UI (страница дашборда остаётся только для тестов) |

### E. Эквалайзер/статус чата
| Место | Что было | Куда переехало |
|---|---|---|
| `app/chat_status.py:32-59` | `QTimer(90 ms)` в `_Wave` | heartbeat, `showEvent`/`hideEvent` останавливают подписку |
| `app/chat_status.py:57-59` | `update()` на весь виджет | `update(self.rect())` |
| `app/ui_fx.py:231-274` | `PulseDot` (1600/900 мс) — не использовался | остаётся, длительности берёт из `player.pulse`/`chat.equalizer` |

### F. Появление окон
| Место | Что было | Куда переехало |
|---|---|---|
| `app/command_palette.py:188-198` | `motion.fade(self)` через opacity effect, только первый показ | `fx_bridge.reveal` → `fade_window` (`windowOpacity`), каждый показ |
| `app/mini_ai.py:311-320` | то же, только первый показ | то же, без `_shown_once` |
| `app/window_chrome.py:198-220` | `setMask(QRegion)` на ресайз — рваные углы на 125 %+ | не трогали (это форма окна, не HUD FX); эффекты больше не навешиваются поверх |
| `app/rounded.py` | мёртвый код масок | не трогали |

### G. Фокус ввода
| Место | Что было | Куда переехало |
|---|---|---|
| `app/hud2/widgets.py:397-408` | рамка композера по `hasFocus()` — мгновенно | реестр содержит `focus.ring`; кольцо остаётся QSS/`paintEvent` (конечное состояние), анимация появится при первом потребителе |

### H. Тосты
| Место | Что было | Куда переехало |
|---|---|---|
| `app/chat_page.py:731-820` | `Toast` с собственным `QPropertyAnimation(180 ms)` на странице, которую shell не показывает | `plugins/hud_fx/toast.py` (`ToastLayer`, очередь до 4, авто-скрытие), `fx_bridge.notify`; старый `Toast` — fallback при выключенном плагине |
| `app/desktop.py:1094,1096,1289` | прямые `toast.show_message(...)` | `notify_user(...)` → HUD FX → fallback |

### I. Прочее (вне HUD FX по ТЗ)
`WeatherIconWidget` (33 мс), `IntroSplash` (16 мс), companion overlay (40 мс),
`TypingIndicator` (150 мс), `chat_page._smooth_scroll_to_bottom` — не входят в
каталог 4.3: это либо контентные анимации, либо отдельные подсистемы. Они
остаются как есть; их тайминги не участвуют в реестре HUD FX.

## 3. Конфликты эффектов: что именно ломалось

1. **`QGraphicsDropShadowEffect` + `QGraphicsOpacityEffect` на предке.** Единственная
   тень в дереве — пузырь чата (`chat_page.py:192-204`). `HudShell.select` навешивал
   opacity-эффект на всю страницу чата (и на любую другую), поэтому любой переход
   на чат с сообщениями попадал в комбинацию из `CHANGELOG.md:230-236`
   («Qt не может совместить прозрачность страницы с тенями карточек»).
   Теперь правило проверяется в одном месте (`HudFxService.page_enter` →
   `has_child_effects`), а не в трёх.
2. **Четыре реализации `fade()`** с разными контрактами очистки эффекта
   (`motion.py` вообще не снимал эффект). Осталась одна реализация в драйвере,
   которая снимает эффект отложенно (`singleShot(0)`) — так же, как это делал
   `hud_components`, чтобы не повторить use-after-free.
3. **`hoverLevel` как встроенный `property`** — Qt-свойство не существовало,
   анимация молча не работала.
4. **`animate_width` на `setFixedWidth`** — Qt клампил ширину по минимуму,
   сворачивание сайдбара «работало» только через скрытие через 200 мс.

## 4. Что осталось осознанно

- `DashboardPage` (со `_ShadowCard`, `PulseCover`, `_flash_widget`) по-прежнему не
  подключена к shell; её тесты (`test_wave8`, `test_wave9e_chat`,
  `test_dashboard_page`) не тронуты. Удаление страницы — отдельная задача, чтобы не
  утащить с собой её разметку в этом релизе.
- `WeatherIconWidget`, `IntroSplash`, companion и typing-индикатор остаются на
  собственных таймерах: они не входят в каталог 4.3.
- `focus.ring` зарегистрирован в реестре, но потребителя ещё нет — кольцо
  остаётся мгновенным (это корректное конечное состояние).
