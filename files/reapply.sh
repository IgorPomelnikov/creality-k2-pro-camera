#!/bin/sh
# Re-apply K2 Pro camera services after a Creality firmware update.
# Binary, config and Moonraker webcam entry live on /mnt/UDISK and in the database.
set -e
SRC=/mnt/UDISK/go2rtc
[ -x "$SRC/go2rtc" ] || { echo "missing $SRC/go2rtc"; exit 1; }
cp "$SRC/go2rtc.init" /etc/init.d/go2rtc
chmod +x /etc/init.d/go2rtc
[ -f "$SRC/webcam.py" ] && cp "$SRC/webcam.py" /usr/share/moonraker/components/webcam.py
rm -f /usr/share/moonraker/components/webcam.pyc
[ -f "$SRC/nginx.conf" ] && cp "$SRC/nginx.conf" /etc/nginx/nginx.conf
[ -f "$SRC/camera.html" ] && cp "$SRC/camera.html" /usr/share/fluidd/camera.html
/etc/init.d/go2rtc enable
/etc/init.d/go2rtc restart
/etc/init.d/nginx restart
/etc/init.d/moonraker restart
echo "camera services reapplied"
