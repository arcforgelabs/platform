-- X Forge default-device priority for Bluetooth nodes (WirePlumber 0.4 Lua).
-- See ../main.lua.d/51-xforge-audio-priority.lua for the ALSA side.

-- A connected BT headset (AirPods Pro) is the preferred output.
table.insert(bluez_monitor.rules, {
  matches = { { { "node.name", "matches", "bluez_output.*" } } },
  apply_properties = { ["priority.session"] = 3000 },
})

-- Never auto-pick a BT mic: recording from it drops the headset to HFP.
table.insert(bluez_monitor.rules, {
  matches = { { { "node.name", "matches", "bluez_input.*" } } },
  apply_properties = { ["priority.session"] = 500 },
})
