ARG BASE
FROM ${BASE}
USER root
COPY google-linux.asc /usr/share/keyrings/google-linux.asc
COPY InRelease /tmp/chrome-release
RUN rm /tmp/chrome-release \
    && echo 'deb [arch=amd64 signed-by=/usr/share/keyrings/google-linux.asc] https://dl.google.com/linux/chrome/deb/ stable main' > /etc/apt/sources.list.d/google-chrome.list \
    && printf 'repo_add_once="false"\nrepo_reenable_on_distupgrade="false"\n' > /etc/default/google-chrome \
    && apt-get update -o APT::Update::Error-Mode=any \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    xfce4 xfce4-terminal mousepad dbus-x11 tigervnc-standalone-server tigervnc-tools xauth \
    google-chrome-stable librsvg2-common fonts-dejavu-core ca-certificates \
    && rm -rf /var/lib/apt/lists/*
# XFCE first-run defaults for new home volumes. Keep the packaged
# applications and their Exec lines. Only the dock copies use Lucide.
COPY icons/ /usr/share/arcforge/icons/
COPY wallpapers/ /usr/share/backgrounds/arcforge/
RUN echo '{"distribution":{"skip_first_run_ui":true}}' > /opt/google/chrome/initial_preferences
USER sandbox
ENV HOME=/home/sandbox
RUN mkdir -p .config/xfce4/xfconf/xfce-perchannel-xml .config/gtk-3.0
COPY --chown=sandbox:sandbox *.xml .config/xfce4/xfconf/xfce-perchannel-xml/
COPY --chown=sandbox:sandbox gtk.css .config/gtk-3.0/
RUN echo 'WebBrowser=google-chrome' > .config/xfce4/helpers.rc
RUN set -eu; \
    for entry in '1 google-chrome globe' '2 thunar folder' '3 xfce4-terminal terminal'; do \
      set -- $entry; dir=".config/xfce4/panel/launcher-$1"; mkdir -p "$dir"; \
      sed "0,/^Icon=/{s|^Icon=.*|Icon=/usr/share/arcforge/icons/$3.svg|;}" \
        "/usr/share/applications/$2.desktop" > "$dir/$2.desktop"; \
      chmod 755 "$dir/$2.desktop"; \
    done
# Keep a copy outside the home mount for the previous Platform launcher.
USER root
RUN cp .config/xfce4/panel/launcher-1/google-chrome.desktop /usr/share/arcforge/browser.desktop
USER sandbox
CMD ["tigervncserver", ":1", "-fg", "-localhost", "no", "-SecurityTypes", "VncAuth", "-PasswordFile", "/run/vnc-passwd", "-geometry", "1600x900", "-xstartup", "/usr/bin/startxfce4", "-nolisten", "tcp"]
