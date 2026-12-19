# Камера Creality K2 Pro для Fluidd и OrcaSlicer

English version: [README.en.md](README.en.md)

Этот репозиторий поднимает штатную камеру K2 Pro во Fluidd и на вкладке принтера в OrcaSlicer.

Проверено на:

- Creality K2 Pro, `192.168.1.9`
- Fluidd `v1.30.0` на порту `4408`
- OrcaSlicer `2.5.4`, Device UI = Fluidd
- root SSH по ключу

## Почему камеры не было

K2 Pro не отдаёт привычный MJPEG. Камера работает так:

1. `cam_app` снимает `/dev/video0`
2. `webrtc_local` отдаёт поток только по WebRTC на порту `8000`

Fluidd и OrcaSlicer ждут MJPEG или снимок JPEG. Штатный nginx проксирует `/webcam/` на порт `8080`, но там ничего не слушает.

Дополнительно старый Moonraker на принтере не сохраняет поле `enabled`. Fluidd читает пустое значение как «камера выключена», поэтому даже добавленная камера не появляется на дашборде.

Имена `http://IP:8080/?action=stream` и `http://IP:8000/` на этой прошивке картинку не дают.

## Что делает установка

```
камера K2 Pro
    -> webrtc_local :8000
    -> go2rtc :1984 и :8555
    -> nginx /go2rtc/ на :4408
    -> Fluidd и OrcaSlicer, режим WebRTC
```

На принтер ставится:

| Путь | Назначение |
| --- | --- |
| `/mnt/UDISK/go2rtc/` | `go2rtc`, конфиг, MJPEG-мост, скрипт восстановления |
| `/etc/init.d/go2rtc` | автозапуск `go2rtc` и MJPEG-моста |
| `/usr/share/moonraker/components/webcam.py` | патч: Moonraker сохраняет `enabled` |
| `/etc/nginx/nginx.conf` | `/webcam/` без буферизации, плюс `/go2rtc/` |

В Moonraker остаётся одна камера:

- имя: `K2 Pro`
- тип: `WebRTC (go2rtc)`
- поток: `/go2rtc/?src=k2pro`
- снимок: `/go2rtc/api/frame.jpeg?src=k2pro`

Живое видео идёт как H.264 без перекодирования в JPEG. Снимок по-прежнему собирается отдельно и занимает несколько секунд. MJPEG-мост на `127.0.0.1:8080` оставлен только для запасного `/webcam/`.

Штатный WebRTC Creality Print не трогается.

## Требования

- root SSH на принтер
- принтер в состоянии `standby`
- на компьютере: `ssh`, `scp`, PowerShell
- Fluidd на `http://<IP>:4408`

## Подключение к принтеру по SSH

Установщик ходит на принтер как `root` и без SSH не запустится. Компьютер и принтер должны быть в одной локальной сети.

### 1. Узнать IP принтера

На экране K2 Pro откройте **Settings → Network** и запишите адрес. В этом проекте принтер доступен как `192.168.1.9`.

Имя вида `K2Pro-XXXX` по сети обычно не резолвится, поэтому в командах используйте IP.

Проверка, что принтер в сети:

```powershell
ping 192.168.1.9
```

Fluidd при этом открывается в браузере: [http://192.168.1.9:4408/](http://192.168.1.9:4408/)

### 2. Включить root на экране принтера

1. Откройте **Settings → Root account information**.
2. Прочитайте предупреждение и отметьте согласие.
3. Подождите 30 секунд и нажмите **Ok**.
4. Если на экране показан пароль root, сохраните его.

Логин всегда `root`. На стоковой прошивке K2 Pro часто используется пароль `creality_2024`. Если пароль уже меняли, берите свой.

### 3. Первый вход по паролю

В PowerShell:

```powershell
ssh root@192.168.1.9
```

При первом подключении SSH спросит:

```text
Are you sure you want to continue connecting (yes/no/[fingerprint])?
```

Введите `yes`. Затем введите пароль root. Символы пароля на экране не отображаются — это нормально.

Если вход удался, появится приглашение оболочки принтера. Выйти: `exit`.

Проверка без интерактивной оболочки:

```powershell
ssh root@192.168.1.9 "hostname; uname -a"
```

### 4. Вход по ключу

`install.ps1` запускает SSH в пакетном режиме и пароль не спрашивает. Для установки нужен вход по ключу.

Если ключа ещё нет:

```powershell
ssh-keygen -t ed25519 -f $env:USERPROFILE\.ssh\id_ed25519
```

Скопировать ключ на принтер:

```powershell
type $env:USERPROFILE\.ssh\id_ed25519.pub | ssh root@192.168.1.9 "mkdir -p /etc/dropbear; cat >> /etc/dropbear/authorized_keys; chmod 600 /etc/dropbear/authorized_keys"
```

На K2 Pro SSH-сервер — Dropbear, поэтому ключ кладётся в `/etc/dropbear/authorized_keys`.

Проверка входа без пароля:

```powershell
ssh -o BatchMode=yes root@192.168.1.9 "echo SSH_OK"
```

Должно напечататься `SSH_OK`.

Удобный алиас в `%USERPROFILE%\.ssh\config`:

```text
Host k2pro
    HostName 192.168.1.9
    User root
    IdentityFile ~/.ssh/id_ed25519
```

После этого можно подключаться так:

```powershell
ssh k2pro
```

### 5. Если SSH не пускает

| Симптом | Что проверить |
| --- | --- |
| `Connection timed out` | IP, Wi-Fi/кабель, что компьютер в той же сети |
| `Connection refused` | root включён на экране принтера, порт 22 открыт |
| `Permission denied` | логин `root` и актуальный пароль с экрана Root account |
| `Host key verification failed` | IP раньше был у другого устройства: `ssh-keygen -R 192.168.1.9` |
| установщик пишет `BatchMode` / `Permission denied` | ключ ещё не установлен, сначала шаг 4 |

После успешного `SSH_OK` можно запускать установку камеры.

## Установка

```powershell
.\install.ps1 -Printer 192.168.1.9
```

Скрипт скачает `go2rtc` v1.9.14 для ARMv7, скопирует файлы, перезапустит сервисы и зарегистрирует камеру.

Проверка:

- Fluidd: [http://192.168.1.9:4408/](http://192.168.1.9:4408/) — на дашборде панель **Cameras** с живым видео
- проверка потока: [http://192.168.1.9:1984/stream.html?src=k2pro&mode=webrtc](http://192.168.1.9:1984/stream.html?src=k2pro&mode=webrtc)
- снимок: [http://192.168.1.9:4408/go2rtc/api/frame.jpeg?src=k2pro](http://192.168.1.9:4408/go2rtc/api/frame.jpeg?src=k2pro)

В OrcaSlicer откройте вкладку принтера. Device UI должен быть `http://192.168.1.9:4408`. Если картинки нет, обновите вкладку.

Если кадр тёмный, включите подсветку камеры в Fluidd или командой `SET_PIN PIN=LED VALUE=1`.

## После обновления прошивки

Прошивка Creality затирает `/etc` и `/usr`. Файлы на `/mnt/UDISK/go2rtc/` и запись камеры в базе Moonraker обычно остаются.

Восстановление:

```sh
ssh root@192.168.1.9 "sh /mnt/UDISK/go2rtc/reapply.sh"
```

Если камера снова пропала из Fluidd, повторно запустите `.\install.ps1`.

## Полезные команды

```sh
ssh root@192.168.1.9 "/etc/init.d/go2rtc restart"
ssh root@192.168.1.9 "netstat -tlnp | grep -E '1984|8080|8000|8554'"
```

Список камер Moonraker:

```text
http://192.168.1.9:7125/server/webcams/list
```

## Откат

Оригиналы лежат в `/mnt/UDISK/go2rtc/backup/`.

```sh
ssh root@192.168.1.9
/etc/init.d/go2rtc stop
/etc/init.d/go2rtc disable
cp /mnt/UDISK/go2rtc/backup/webcam.py.orig /usr/share/moonraker/components/webcam.py
cp /mnt/UDISK/go2rtc/backup/nginx.conf.orig /etc/nginx/nginx.conf
rm -f /usr/share/moonraker/components/webcam.pyc
/etc/init.d/nginx restart
/etc/init.d/moonraker restart
```

После отката камера снова будет доступна только в Creality Print.

## Состав репозитория

- `README.en.md` — английская версия этой инструкции
- `install.ps1` — установка с Windows
- `files/go2rtc.yaml` — конфиг реле WebRTC
- `files/mjpeg_bridge.py` — запасные JPEG-снимки на `/webcam/`
- `files/go2rtc.init` — служба OpenWrt
- `files/webcam.py` — патч Moonraker
- `files/nginx.conf` — прокси Fluidd
- `files/reapply.sh` — восстановление после обновления прошивки
