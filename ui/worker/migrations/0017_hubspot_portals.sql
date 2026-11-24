-- The Arc Forge HubSpot app (hubspot.ts, issue #1723): which box gets each
-- HubSpot portal's events. One portal goes to one box, and one box has one
-- portal. No token is kept here: the box keeps its own refresh token.
CREATE TABLE hubspot_portals (
  portal_id TEXT NOT NULL UNIQUE,
  account_id TEXT NOT NULL,
  box_id TEXT PRIMARY KEY,
  connected_by TEXT NOT NULL,
  connected_at INTEGER NOT NULL
);
