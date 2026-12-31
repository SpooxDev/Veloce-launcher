<p align="center">
  <img src="assets/banner.png" alt="Veloce Launcher" width="100%" />
</p>

<p align="center">
  <a href="https://veloce.edgeone.dev"><img src="https://img.shields.io/badge/сайт-veloce.edgeone.dev-8B5CF6?style=flat-square" alt="Сайт" /></a>
  <a href="https://t.me/Spooxydev"><img src="https://img.shields.io/badge/telegram-@Spooxydev-2AABEE?style=flat-square&logo=telegram&logoColor=white" alt="Telegram" /></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-3b3b4f?style=flat-square" alt="Платформы" />
  <img src="https://img.shields.io/badge/Minecraft-1.8.9%2B-62B47A?style=flat-square" alt="Minecraft" />
</p>

<p align="center">
  Лаунчер Minecraft для обычной игры: сборки, моды, скины, проверка проблем и запуск в одном окне.
</p>

---

## Скриншоты

<table>
  <tr>
    <td><img src="site/img/screen-main.jpg" alt="Главный экран" width="100%" /></td>
    <td><img src="site/img/screen-skins.jpg" alt="Скины" width="100%" /></td>
  </tr>
  <tr>
    <td align="center">Главный экран</td>
    <td align="center">Скины и 3D-модель</td>
  </tr>
  <tr>
    <td><img src="site/img/screen-check.jpg" alt="Проверка" width="100%" /></td>
    <td><img src="site/img/screen-builds.jpg" alt="Сборки" width="100%" /></td>
  </tr>
  <tr>
    <td align="center">Проверка и автофикс</td>
    <td align="center">Сборки</td>
  </tr>
</table>

## Возможности

**Запуск и версии**
- Minecraft 1.8.9+.
- Загрузчики: Vanilla, Fabric, Forge, Quilt.
- Автоустановка версии и загрузчика, подбор Java.

**Сборки**
- Отдельные профили под разные версии и моды.
- Свои настройки памяти, загрузчика и описания.

**Моды**
- Поиск и установка модов из Modrinth прямо в лаунчере.
- Установка зависимостей.
- Включение, отключение и удаление установленных модов.

**Скины**
- 3D-просмотр скина на главной вкладке.
- Свой PNG-скин (64×64 / 64×32) или скин по нику игрока.
- Анимации модели и управление ракурсом.
- Установка CustomSkinLoader для отображения скина в игре (Fabric/Forge/Quilt).

**Проверка**
- Проверка сборок, Java, модов и настроек скина.
- Понятное описание проблемы и способа исправления.
- Автофикс безопасных проблем.

**Ещё**
- Veloce LAN — игра по сети по коду комнаты.
- Темы и настройки интерфейса.
- Аккаунты/ники для запуска.

## Скачать

| Платформа | Файл |
|---|---|
| Windows | `Veloce-Windows.zip` (EXE + установщик) |
| Linux | `Veloce-Linux.zip` (`run.sh`) |
| macOS | `Veloce-macOS.zip` (`run.command`) |
| Исходники | `Veloce-Source-GitHub.zip` |

## Запуск

### Windows
Распакуйте архив и запустите `Veloce Launcher.exe`.

### Linux
```bash
chmod +x run.sh
./run.sh
```

### macOS
```bash
chmod +x run.command
./run.command
```

Для Linux/macOS нужен Python 3.11+. На Linux может понадобиться WebKitGTK.

## Сборка

```bash
python -m pip install --upgrade pywebview minecraft-launcher-lib pyinstaller pillow requests paho-mqtt
```

- Windows: `build.bat`
- Linux: `./build_linux.sh`
- macOS: `./build_macos.sh`

GitHub Actions: `.github/workflows/build.yml`

## Структура проекта

```text
main.py          точка входа
veloce/          логика лаунчера
web/             интерфейс
assets/          иконки, баннер, фоны
site/            сайт
tools/           вспомогательные скрипты
```

## Контакты

- Сайт: [veloce.edgeone.dev](https://veloce.edgeone.dev)
- Telegram: [@Spooxydev](https://t.me/Spooxydev)
