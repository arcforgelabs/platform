ALTER TABLE box_archives ADD COLUMN start_after BIGINT;
ALTER TABLE box_archives ADD COLUMN capture_claimed_at BIGINT;
ALTER TABLE box_archives ADD COLUMN fast_tracked_by TEXT;
