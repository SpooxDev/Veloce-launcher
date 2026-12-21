# Veloce Launcher

Лёгкий Minecraft-лаунчер для Windows (Python + WebView2) с поддержкой **Minecraft 1.8.9+**, загрузчиков **Vanilla / Fabric / Forge / Quilt**, сборок, серверов, установки модов и встроенной сетью Veloce LAN.

![Veloce Launcher](site_screenshot.png)

## Возможности

- **Аккаунты (оффлайн):** выбор ника при каждом запуске (1–16 символов), случайный ник, история ников.
- **Сборки:** отдельные профили с уникальным `id`, версией Minecraft, загрузчиком, RAM, иконкой и описанием.
- **Установка и запуск:** автоматическая установка версии/загрузчика, автоподбор Java (путь вручную → runtime в `.minecraft/runtime` → системная Java), понятные ошибки в UI.
- **Моды (Modrinth):** поиск модов по версии/лоадеру, установка в 1 клик, проверка зависимостей, список установленных модов, удаление.
- **Сервера:** добавление/удаление, проверка статуса, количество игроков, быстрый вход.
- **Veloce LAN:** игра по сети без установки сторонних VPN-программ. Хост создаёт комнату и получает код, друг вводит код и подключается по локальному адресу `127.0.0.1:<порт>` в Minecraft. Работает через собственный TCP-over-MQTT relay.
- **Настройки:** 9 фонов, 4 темы (зелёная, фиолетовая, синяя, золотая), путь к `.minecraft` и Java, память, автозакрытие лаунчера.
- **Поддержка проекта:** отдельная вкладка с настраиваемыми ссылками (`web/app.js` → `SUPPORT_METHODS`).

## Скачать

Готовые сборки лежат в Releases (или в `dist/` после сборки):
- `Veloce Launcher.exe` — портативная версия
- `VeloceLauncherSetup.exe` — установщик (WebView2)

## Запуск из исходников

Требования:
- Windows 10/11
- Python 3.11+ (рекомендуется 3.12/3.13/3.15)
- Microsoft Edge WebView2 Runtime

```bat
py -m pip install pywebview minecraft-launcher-lib pyinstaller pillow requests
py main.py
```

## Сборка EXE

```bat
build.bat
```

Или вручную:

```bat
py -m PyInstaller --noconfirm --clean --onefile --windowed --name "Veloce Launcher" --icon "assets/icon.ico" --add-data "web;web" --add-data "assets;assets" --hidden-import clr_loader --hidden-import pythonnet --collect-all webview main.py
```

## Структура проекта

```text
main.py                 # Точка входа, WebView API, запуск UI
veloce/                 # Логика: БД, Minecraft, моды, Veloce LAN, настройки
web/                    # Интерфейс (HTML/CSS/JS)
assets/                 # Иконки и фоны
tools/                  # Вспомогательные скрипты (иконки/фоны)
installer.py            # Исходник установщика
installer_ui.html       # UI установщика
build.bat               # Сборка
```

## Примечания

- Для современных версий Minecraft обычно нужна Java 21. Лаунчер может использовать Java из настроек, runtime Minecraft или системную Java.
- Veloce LAN использует публичные MQTT-брокеры как транспорт (без аккаунтов), поэтому обоим игрокам нужен интернет и открытый лаунчер.
- NeoForge в `minecraft_launcher_lib 8.0` может не поддерживаться автоматически.

## Лицензия

Добавьте файл `LICENSE` с нужной лицензией (например MIT) перед публикацией.
