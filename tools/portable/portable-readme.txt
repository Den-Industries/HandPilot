HandPilot - control your computer with hand gestures (Windows 10/11, 64-bit)
(Русский текст - ниже)

HOW TO START
  1. Extract the WHOLE archive into any folder (do not run it from inside the archive window).
  2. Run HandPilot.exe. The icon appears in the tray; the tutorial opens on the first start.

Nothing to install. No internet needed: Python and all libraries are inside the runtime folder.
Settings are kept in %APPDATA%\HandPilot. The registry is only touched if you turn on
"Start with the system" in Settings.
The interface language follows Windows; change it in Settings -> General or in the tray menu.

IF IT DOES NOT START
  - Run HandPilot-debug.bat: it shows error messages in a window.
  - Log: %APPDATA%\HandPilot\handpilot.log, start-up errors: %APPDATA%\HandPilot\crash.log
  - An antivirus may complain about HandPilot.exe (a small unsigned launcher).
    Add the folder to the exclusions or start it with HandPilot-debug.bat.
  - The camera must be allowed (Settings - Privacy - Camera - let desktop apps access the camera).

Gestures: README.md

-----------------------------------------------------------------------------------------------

HandPilot - управление компьютером жестами рук (Windows 10/11, 64 бит)

ЗАПУСК
  1. Распакуйте архив ЦЕЛИКОМ в любую папку (не запускайте из окна архива).
  2. Запустите HandPilot.exe. Значок появится в трее, при первом запуске откроется обучение.

Установка не нужна. Интернет не нужен: Python и все библиотеки лежат внутри папки runtime.
Настройки хранятся в %APPDATA%\HandPilot. В реестр программа пишет, только если включить
«Запускать вместе с системой» в настройках.
Язык интерфейса берётся из Windows; сменить его можно в «Настройки -> Общие» или в меню трея.

ЕСЛИ НЕ ЗАПУСКАЕТСЯ
  - Запустите HandPilot-debug.bat: он показывает сообщения об ошибках в окне.
  - Лог: %APPDATA%\HandPilot\handpilot.log, ошибки запуска: %APPDATA%\HandPilot\crash.log
  - Антивирус может ругаться на HandPilot.exe (маленький неподписанный лаунчер).
    Добавьте папку в исключения или запускайте через HandPilot-debug.bat.
  - Камеру должно быть можно открыть (Параметры - Конфиденциальность - Камера - разрешить
    классическим приложениям).

Подробности о жестах: README.ru.md
