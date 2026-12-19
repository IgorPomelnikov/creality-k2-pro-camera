# Creality K2 Pro camera for Fluidd and OrcaSlicer

Русская версия: [README.md](README.md)

This repository brings the stock K2 Pro camera into Fluidd and the printer tab in OrcaSlicer.

Verified on:

- Creality K2 Pro, `192.168.1.9`
- Fluidd `v1.30.0` on port `4408`
- OrcaSlicer `2.5.4`, Device UI = Fluidd
- root SSH with a key

## Why the camera was missing

The K2 Pro does not expose a normal MJPEG stream. The camera works like this:

1. `cam_app` captures `/dev/video0`
2. `webrtc_local` serves the stream only over WebRTC on port `8000`

Fluidd and OrcaSlicer expect MJPEG or a JPEG snapshot. Stock nginx proxies `/webcam/` to port `8080`, but nothing listens there.

The old Moonraker on the printer also drops the `enabled` field. Fluidd treats an empty value as "camera disabled", so even an added camera does not appear on the dashboard.

URLs such as `http://IP:8080/?action=stream` and `http://IP:8000/` do not produce a picture on this firmware.

## What the install does

```
K2 Pro camera
    -> webrtc_local :8000
    -> go2rtc :1984 and :8555
    -> nginx /go2rtc/ on :4408
    -> Fluidd and OrcaSlicer, WebRTC mode
```

The installer puts these files on the printer:

| Path | Purpose |
| --- | --- |
| `/mnt/UDISK/go2rtc/` | `go2rtc`, config, JPEG bridge, restore script |
| `/etc/init.d/go2rtc` | autostart for `go2rtc` and the JPEG bridge |
| `/usr/share/moonraker/components/webcam.py` | patch: Moonraker keeps `enabled` |
| `/etc/nginx/nginx.conf` | `/webcam/` without buffering, plus `/go2rtc/` |

Moonraker keeps one camera:

- name: `K2 Pro`
- type: `WebRTC (go2rtc)`
- stream: `/go2rtc/?src=k2pro`
- snapshot: `/go2rtc/api/frame.jpeg?src=k2pro`

Live video is H.264 with no JPEG transcoding. A snapshot is still built separately and takes several seconds. The JPEG bridge on `127.0.0.1:8080` remains only as a fallback for `/webcam/`.

Stock Creality Print WebRTC is left unchanged.

## Requirements

- root SSH to the printer
- printer in `standby`
- on the computer: `ssh`, `scp`, PowerShell
- Fluidd at `http://<IP>:4408`

## Connect to the printer over SSH

The installer connects to the printer as `root` and will not start without SSH. The computer and the printer must be on the same local network.

### 1. Find the printer IP

On the K2 Pro screen open **Settings → Network** and note the address. In this project the printer is `192.168.1.9`.

A name such as `K2Pro-XXXX` usually does not resolve on the network, so use the IP in the commands.

Check that the printer is reachable:

```powershell
ping 192.168.1.9
```

Fluidd opens in the browser at [http://192.168.1.9:4408/](http://192.168.1.9:4408/)

### 2. Enable root on the printer screen

1. Open **Settings → Root account information**.
2. Read the warning and accept it.
3. Wait 30 seconds and press **Ok**.
4. If the screen shows a root password, save it.

The login is always `root`. Stock K2 Pro firmware often uses the password `creality_2024`. If the password was changed, use your own.

### 3. First login with a password

In PowerShell:

```powershell
ssh root@192.168.1.9
```

On the first connection SSH asks:

```text
Are you sure you want to continue connecting (yes/no/[fingerprint])?
```

Type `yes`. Then enter the root password. The characters are not shown while you type. That is normal.

If login succeeds, the printer shell prompt appears. To leave: `exit`.

Check without an interactive shell:

```powershell
ssh root@192.168.1.9 "hostname; uname -a"
```

### 4. Login with a key

`install.ps1` runs SSH in batch mode and does not ask for a password. Installation needs key login.

If you do not have a key yet:

```powershell
ssh-keygen -t ed25519 -f $env:USERPROFILE\.ssh\id_ed25519
```

Copy the key to the printer:

```powershell
type $env:USERPROFILE\.ssh\id_ed25519.pub | ssh root@192.168.1.9 "mkdir -p /etc/dropbear; cat >> /etc/dropbear/authorized_keys; chmod 600 /etc/dropbear/authorized_keys"
```

The K2 Pro SSH server is Dropbear, so the key goes into `/etc/dropbear/authorized_keys`.

Check login without a password:

```powershell
ssh -o BatchMode=yes root@192.168.1.9 "echo SSH_OK"
```

It should print `SSH_OK`.

A convenient alias in `%USERPROFILE%\.ssh\config`:

```text
Host k2pro
    HostName 192.168.1.9
    User root
    IdentityFile ~/.ssh/id_ed25519
```

After that you can connect with:

```powershell
ssh k2pro
```

### 5. If SSH fails

| Symptom | What to check |
| --- | --- |
| `Connection timed out` | IP, Wi-Fi or cable, and that the computer is on the same network |
| `Connection refused` | root is enabled on the printer screen, port 22 is open |
| `Permission denied` | login `root` and the current password from the Root account screen |
| `Host key verification failed` | this IP previously belonged to another device: `ssh-keygen -R 192.168.1.9` |
| installer prints `BatchMode` / `Permission denied` | the key is not installed yet, do step 4 first |

After a successful `SSH_OK`, you can install the camera.

## Install

```powershell
.\install.ps1 -Printer 192.168.1.9
```

The script downloads `go2rtc` v1.9.14 for ARMv7, copies the files, restarts the services, and registers the camera.

Check:

- Fluidd: [http://192.168.1.9:4408/](http://192.168.1.9:4408/) — the dashboard **Cameras** panel shows live video
- stream check: [http://192.168.1.9:1984/stream.html?src=k2pro&mode=webrtc](http://192.168.1.9:1984/stream.html?src=k2pro&mode=webrtc)
- snapshot: [http://192.168.1.9:4408/go2rtc/api/frame.jpeg?src=k2pro](http://192.168.1.9:4408/go2rtc/api/frame.jpeg?src=k2pro)

In OrcaSlicer open the printer tab. Device UI must be `http://192.168.1.9:4408`. If there is no picture, refresh the tab.

If the image is dark, turn on the camera light in Fluidd or with `SET_PIN PIN=LED VALUE=1`.

## After a firmware update

Creality firmware wipes `/etc` and `/usr`. Files in `/mnt/UDISK/go2rtc/` and the Moonraker camera entry usually remain.

Restore:

```sh
ssh root@192.168.1.9 "sh /mnt/UDISK/go2rtc/reapply.sh"
```

If the camera disappears from Fluidd again, run `.\install.ps1` once more.

## Useful commands

```sh
ssh root@192.168.1.9 "/etc/init.d/go2rtc restart"
ssh root@192.168.1.9 "netstat -tlnp | grep -E '1984|8080|8000|8554'"
```

Moonraker camera list:

```text
http://192.168.1.9:7125/server/webcams/list
```

## Rollback

Originals are stored in `/mnt/UDISK/go2rtc/backup/`.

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

After rollback the camera is available only in Creality Print again.

## Repository contents

- `README.md` — Russian version of this guide
- `install.ps1` — Windows installer
- `files/go2rtc.yaml` — WebRTC relay config
- `files/mjpeg_bridge.py` — fallback JPEG snapshots on `/webcam/`
- `files/go2rtc.init` — OpenWrt service
- `files/webcam.py` — Moonraker patch
- `files/nginx.conf` — Fluidd proxy
- `files/reapply.sh` — restore after a firmware update
