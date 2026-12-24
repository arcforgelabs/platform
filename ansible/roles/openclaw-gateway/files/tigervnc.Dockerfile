ARG BASE
FROM ${BASE}
USER root
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    xfce4 xfce4-terminal mousepad dbus-x11 tigervnc-standalone-server tigervnc-tools xauth \
    firefox-esr fonts-dejavu-core ca-certificates \
    && rm -rf /var/lib/apt/lists/*
USER sandbox
ENV HOME=/home/sandbox
CMD ["tigervncserver", ":1", "-fg", "-localhost", "no", "-SecurityTypes", "VncAuth", "-PasswordFile", "/run/vnc-passwd", "-geometry", "1600x900", "-xstartup", "/usr/bin/startxfce4", "-nolisten", "tcp"]
