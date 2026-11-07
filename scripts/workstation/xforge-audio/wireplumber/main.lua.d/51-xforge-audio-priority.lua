-- X Forge default-device priority for ALSA nodes (WirePlumber 0.4 Lua).
--
-- WirePlumber picks the default sink/source as: the configured default if
-- present, then recently configured defaults, then the highest
-- priority.session. These values only decide the fallback when the device you
-- picked is absent; a manual choice (GNOME Sound, wpctl set-default) sticks.
--
-- Bluetooth nodes are ranked in ../bluetooth.lua.d/51-xforge-audio-priority.lua
-- (bluez_output 3000 beats everything here; bluez_input sits at the bottom).
-- Unlisted devices keep WirePlumber's own values (~700-2000).

local function prio(node_name, value)
  table.insert(alsa_monitor.rules, {
    matches = { { { "node.name", "matches", node_name } } },
    apply_properties = { ["priority.session"] = value },
  })
end

-- Output: RIG 800HX > Scarlett Solo > onboard analog jack > monitor HDMI.
prio("alsa_output.usb-Plantronics_RIG_800HX-*", 2800)
prio("alsa_output.usb-Focusrite_Scarlett_Solo_USB_*", 2600)
prio("alsa_output.pci-0000_6c_00.6.*", 2400) -- Family 17h/19h HDA (only exists with a jack plugged)
prio("alsa_output.pci-0000_6c_00.1.*", 2200) -- Rembrandt HDMI -> G34WQC

-- Input: Antlion > RIG 800HX > Scarlett Solo > USB camera > onboard mic.
prio("alsa_input.usb-Antlion_Audio_Antlion_Wireless_Microphone-*", 3000)
prio("alsa_input.usb-Plantronics_RIG_800HX-*", 2800)
prio("alsa_input.usb-Focusrite_Scarlett_Solo_USB_*", 2600)
prio("alsa_input.usb-Sonix_*_Camera_*", 2400)
prio("alsa_input.pci-0000_6c_00.6.*", 2200)
