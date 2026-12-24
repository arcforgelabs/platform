ARG BASE
FROM ${BASE}
USER root
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    xfce4 xfce4-terminal mousepad dbus-x11 tigervnc-standalone-server tigervnc-tools xauth \
    firefox-esr librsvg2-common fonts-dejavu-core ca-certificates \
    && rm -rf /var/lib/apt/lists/*
# XFCE first-run defaults for new home volumes. Keep the packaged
# applications and their Exec lines. Only the dock copies use Lucide.
COPY icons/ /usr/share/arcforge/icons/
COPY wallpapers/ /usr/share/backgrounds/arcforge/
USER sandbox
ENV HOME=/home/sandbox
RUN mkdir -p .config/xfce4/xfconf/xfce-perchannel-xml .config/gtk-3.0
COPY --chown=sandbox:sandbox *.xml .config/xfce4/xfconf/xfce-perchannel-xml/
COPY --chown=sandbox:sandbox gtk.css .config/gtk-3.0/
RUN set -eu; \
    sed -i 's/google-chrome.desktop/firefox-esr.desktop/' .config/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml; \
    for entry in '1 firefox-esr globe' '2 thunar folder' '3 xfce4-terminal terminal'; do \
      set -- $entry; dir=".config/xfce4/panel/launcher-$1"; mkdir -p "$dir"; \
      sed "0,/^Icon=/{s|^Icon=.*|Icon=/usr/share/arcforge/icons/$3.svg|;}" \
        "/usr/share/applications/$2.desktop" > "$dir/$2.desktop"; \
      chmod 755 "$dir/$2.desktop"; \
    done
CMD ["tigervncserver", ":1", "-fg", "-localhost", "no", "-SecurityTypes", "VncAuth", "-PasswordFile", "/run/vnc-passwd", "-geometry", "1600x900", "-xstartup", "/usr/bin/startxfce4", "-nolisten", "tcp"]
