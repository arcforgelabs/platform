FROM arc-sandbox:bookworm-tools-v1
USER root
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    xfce4 xfce4-terminal mousepad dbus-x11 tigervnc-standalone-server xauth x11-utils \
    xdotool python3-pil socat firefox-esr fonts-dejavu-core ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY desktop /usr/local/bin/arc-desktop
COPY proof /usr/local/bin/arc-proof
RUN chmod 0755 /usr/local/bin/arc-proof /usr/local/bin/arc-desktop
USER sandbox
