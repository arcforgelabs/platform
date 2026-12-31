CREATE TABLE legal_acceptances (
  issuer TEXT NOT NULL,
  user_uid TEXT NOT NULL,
  terms_hash TEXT NOT NULL,
  use_hash TEXT NOT NULL,
  privacy_hash TEXT NOT NULL,
  statement TEXT NOT NULL,
  accepted_at INTEGER NOT NULL,
  PRIMARY KEY (issuer, user_uid, terms_hash, use_hash)
);
