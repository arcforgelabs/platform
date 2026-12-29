# #2904: the provider models rules as a list. An insertion can otherwise
# transfer an existing UID to another rule. Use the live post-#2828 IDs.
# Allocate a new, unique UID for each new name in these two groups.
locals {
  alert_rule_uids = {
    health = {
      "CPU overload"                          = "eg2nds91ol05db"
      "Console database copy check not run"   = "dg2nds91tksu8b"
      "Console database copy old"             = "cg2nds91yklj4d"
      "Console database restore test failing" = "dg2nds9262akge"
      "Disk almost full"                      = "bg2nds92b239cd"
      "Memory almost full"                    = "fg2nds92g1vy8d"
      "Public page certificate ends soon"     = "bg2nds92l1on4d"
      "Public page down"                      = "eg8p7jc07xhxcd"
      "Service failed"                        = "dg8p7jc0cxam8b"
      "Swap almost full"                      = "dg8p7jc0mww00f"
    }
    security = {
      "Alloy scrape failing"                    = "bg2nds923ke80b"
      "Cloud audit poller stale"                = "bg2nds93k09hce"
      "Evidence archive stale"                  = "fg2nds93p0268f"
      "Gateway silent"                          = "dg2nds92b239da"
      "Grafana Cloud allowance exceeded"        = "dg2nds92g1vy9a"
      "Grafana Cloud live usage near allowance" = "fg2nds92l1on5b"
      "Grafana Cloud overage growing"           = "dg2nds92sjdogd"
      "Grafana Cloud series near allowance"     = "ag2nds92xj6dcd"
      "Grafana Cloud spend over limit"          = "bg2nds937irr4b"
      "Host silent"                             = "ag2nds93cikg0f"
      "Key due within 30 days"                  = "eg2nds93tzuv4f"
      "Key past its date"                       = "ag2nds93yznk0a"
      "Key register not read"                   = "dg2nds946hclcc"
      "No Wazuh alerts in Loki"                 = "ag4351v133ncwf"
      "OpenBao audit write failure"             = "dg4351v183g1sc"
      "OpenBao down"                            = "fg4351v1fl534e"
      "OpenBao host silent"                     = "fg4ace3l4s4xsf"
      "OpenBao no active node"                  = "bg4jksqr3h7nkb"
      "OpenBao sealed"                          = "cg4jmef5jwyyob"
      "OpenBao snapshot old"                    = "cg4jmef5owrnkb"
      "Wazuh agent disconnected"                = "dg4klsilkwpa8f"
      "Wazuh critical event"                    = "ag8p7jch3w3cwd"
      "Wazuh high event"                        = "eg8p7jch8vw1se"
      "arcforge.au name servers changed"        = "eg8p7jchgdl34f"
    }
  }
}
