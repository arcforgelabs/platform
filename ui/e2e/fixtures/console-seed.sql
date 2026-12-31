BEGIN;
CREATE SCHEMA fixture;
-- Local substitutes for the directory, KV, gateway and service providers.
CREATE TABLE fixture.org(id text primary key, name text, shadow text);
INSERT INTO fixture.org VALUES ('c7k2mq','North Shore','test:c7k2mq:cus_local'),('c2t2pv','Studio',null);
CREATE TABLE fixture.person(uid text primary key, first text, last text, email text);
INSERT INTO fixture.person VALUES ('owner','Jordan','Lee','jordan@example.test'),('member','Alex','Chen','alex@example.test');
CREATE TABLE fixture.membership(account text references fixture.org,uid text references fixture.person,role text,primary key(account,uid));
INSERT INTO fixture.membership VALUES ('c7k2mq','owner','owner'),('c2t2pv','owner','owner'),('c7k2mq','member','member');
CREATE TABLE fixture.viewer(mode text primary key,uid text references fixture.person,staff boolean,pilot boolean,only_org text references fixture.org,unassigned boolean);
INSERT INTO fixture.viewer VALUES ('team','owner',false,false,null,false),('solo','owner',false,false,'c7k2mq',false),('connected','owner',false,true,'c7k2mq',false),('new','owner',false,false,null,true),('staff','owner',true,false,null,false),('member','member',false,false,null,false);
CREATE TABLE fixture.agent(account text references fixture.org,id text primary key,label text,palette text,status text,users text[],metrics jsonb,retention int,last_backup timestamptz);
INSERT INTO fixture.agent VALUES
('c7k2mq','bbc123','Scout','red','online','{member}','{"cpuPercent":18,"memoryBytes":4294967296,"storageBytes":25769803776}',7,now()-interval '2 hours'),
('c7k2mq','bef456','Luna','blue',null,'{}','{"cpuPercent":24,"memoryBytes":4294967296,"storageBytes":25769803776}',7,now()-interval '2 hours');
CREATE TABLE fixture.customize(agent text primary key references fixture.agent,plugins text[],skills text[]);
INSERT INTO fixture.customize VALUES
 ('bbc123','{GitHub,Slack,Calendar}','{Release review,Meeting notes}'),
 ('bef456','{Google Drive,Sheets}','{Invoice review,Expense reports}');
CREATE TABLE fixture.session(agent text references fixture.agent,uid text references fixture.person,at_ms bigint,status text);
INSERT INTO fixture.session SELECT id,'owner',extract(epoch from now())*1000-3600000,'completed' FROM fixture.agent;
INSERT INTO fixture.session
SELECT id,'owner',extract(epoch from now())*1000-i::bigint*86400000-n*3600000,'completed'
FROM fixture.agent CROSS JOIN generate_series(8,29) i CROSS JOIN LATERAL generate_series(1,1+(i*7)%5) n
WHERE account='c7k2mq' AND id='bbc123' AND i%6<>0;
CREATE TABLE fixture.presence(
  account text, uid text, online_since timestamptz NOT NULL, online_until timestamptz NOT NULL,
  PRIMARY KEY(account,uid), FOREIGN KEY(account,uid) REFERENCES fixture.membership(account,uid)
);
INSERT INTO fixture.presence VALUES
('c7k2mq','owner',now()-interval '3 hours',now()+interval '12 hours'),
('c7k2mq','member',now()-interval '6 hours',now()-interval '2 hours');

INSERT INTO fixture.session VALUES ('bbc123','member',extract(epoch from now())*1000-172800000,'completed');
ALTER TABLE fixture.session ADD PRIMARY KEY(agent,at_ms), ADD COLUMN title text, ADD COLUMN preview text;
WITH ranked AS (
  SELECT agent,at_ms,row_number() OVER (ORDER BY at_ms DESC,agent) AS n FROM fixture.session
), examples(n,title,preview) AS (VALUES
 (1,'Prepare the weekly briefing','The draft is ready. I grouped the updates by project and highlighted the three decisions we need before Friday.'),
 (2,'December invoice review','I matched the invoices against the payment records. Two receipts still need to be attached to the expense report.'),
 (3,'Connect the studio laptop','The laptop is paired. You can now select it from Systems when you start a session.'),
 (4,'Organise the shared drive','I found three duplicate folders and put together a list for you to review before archiving.'),
 (5,'Client onboarding checklist','I added the access steps and a reminder to confirm the handover date with the client.'),
 (6,'Compare supplier quotes','The second proposal includes delivery and installation. I added both options to the comparison table.'),
 (7,'Project planning notes','I grouped the outstanding tasks by owner and added the milestones from the meeting notes.')
)
UPDATE fixture.session s SET
 title=coalesce(e.title,'Daily briefing for '||to_char(to_timestamp(s.at_ms/1000),'DD Mon, HH24:MI')),
 preview=coalesce(e.preview,'I reviewed the project updates and prepared a summary of the outstanding tasks for the team.')
FROM ranked r LEFT JOIN examples e ON e.n=r.n WHERE s.agent=r.agent AND s.at_ms=r.at_ms;
CREATE TABLE fixture.preference(account text references fixture.org,uid text references fixture.person,category text,enabled boolean);
INSERT INTO fixture.preference SELECT account,uid,category,true FROM fixture.membership CROSS JOIN unnest(array['agent.ready','backup.failed','support.reply','billing','incident']) category WHERE role='owner' or category<>'billing';
CREATE TABLE fixture.integration(account text references fixture.org,name text,description text);
CREATE TABLE fixture.catalog(path text primary key,mime text,data bytea);
CREATE TABLE fixture.service(account text references fixture.org,path text,body jsonb);
INSERT INTO fixture.service VALUES
(null,'/checkout/status','{"status":null}'),
(null,'/api/staff/box-build-requests','{"requests":[]}'),
(null,'/api/staff/adoptions','{"adoptions":[]}'),
(null,'/api/orders','{"products":[]}'),
('c7k2mq','local-gateways','[]'),('c2t2pv','local-gateways','[]');
-- Proposed provider snapshots are deliberately outside the console schema.
CREATE TABLE fixture.funding(account text primary key references fixture.org,wallet jsonb,rate jsonb);
INSERT INTO fixture.funding VALUES ('c7k2mq',
'{"currency":"AUD","revision":"wallet-1","heldE8":200000000,"settledNotPostedE8":50000000,"purchaseOptions":{"minimumCents":500,"maximumCents":86956521,"feeBps":1500,"presetsCents":[2000,5000,10000]}}',
'{"currency":"AUD","revision":"quote-1","sku":"standard","region":"syd","hourlyE8":11628000,"minimumHoldE8":11628000,"monthlyHours":672,"supplierPriceVersion":"price-1","fxVersion":"fx-1"}');

-- Simulated provider measurements. The credit ledger posts daily totals.
-- One standard Vultr VM deployed this week, below its monthly cap.
CREATE TABLE fixture.meter (
  account text references fixture.org, day text, meter text,
  quantity numeric not null, amount_e8 bigint not null,
  primary key(account,day,meter)
);
INSERT INTO fixture.meter
SELECT account, to_char(slot,'YYYY-MM-DD'), 'vultr_hour', count(*),
  count(*) * (rate->>'hourlyE8')::bigint
FROM fixture.funding CROSS JOIN generate_series(
  date_trunc('hour',now() at time zone 'UTC') - interval '143 hours',
  date_trunc('hour',now() at time zone 'UTC'), interval '1 hour'
) slot
GROUP BY account, rate, to_char(slot,'YYYY-MM-DD');

-- R2 Standard. Each daily peak contributes 1/30 of its GB to GB-months.
-- Example AUD rate only. Operations are within the simulated included allowance.
WITH samples AS (
 SELECT to_char(now() at time zone 'UTC' - i*interval '1 day','YYYY-MM-DD') as day,
   (120 + i%5*3)::numeric as peak_gb, i FROM generate_series(0,29) i
)
INSERT INTO fixture.meter
SELECT 'c7k2mq', day, 'r2_gb_month', peak_gb/30, round(peak_gb/30 * 2250000) FROM samples
UNION ALL SELECT 'c7k2mq',day,'r2_class_a',18+i%5,0 FROM samples
UNION ALL SELECT 'c7k2mq',day,'r2_class_b',4+i%3,0 FROM samples;

-- All local provider receipts use the shared prepaid event envelope.
-- Contract identity is held by the payer mapping, never a browser parameter.
INSERT INTO console.credit_accounts(account_id,metronome_customer_id,metronome_contract_id)
VALUES ('c7k2mq','local-customer','local-contract');
INSERT INTO fixture.meter
SELECT 'c7k2mq',to_char(now() at time zone 'UTC' - i*interval '1 day','YYYY-MM-DD'),
'tokens', cents*1200,cents*1000000
FROM generate_series(0,29) i
CROSS JOIN LATERAL (select 25+(i*53+i*i*3)%135 as cents) rates;

CREATE TABLE fixture.usage_event (
 account text references fixture.org, contract text not null, day text not null,
 meter text not null, event jsonb not null, pending boolean not null,
 primary key(account,day,meter),
 foreign key(account,day,meter) references fixture.meter(account,day,meter)
);
CREATE UNIQUE INDEX usage_transaction ON fixture.usage_event ((event->>'transaction_id'));
-- Keep the legacy cents balance in sync with the local outbox. Aggregate
-- all E8 debits before converting to cents, including unsettled usage.
CREATE FUNCTION fixture.refresh_usage_balance() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  DELETE FROM console.credit_usage WHERE kind='shared_aud_usage' AND transaction_id LIKE 'fixture-%';
  INSERT INTO console.credit_usage(transaction_id,account_id,kind,cents,created_at,sent_at)
  SELECT 'fixture-'||account,account,'shared_aud_usage',
    round(sum((event->'properties'->>'amount_aud_1e8')::numeric)/1000000),
    extract(epoch from now())*1000,case when not bool_or(pending) then extract(epoch from now())*1000 end
  FROM fixture.usage_event JOIN console.credit_accounts ON account_id=account
    AND metronome_contract_id=contract AND metronome_customer_id=event->>'customer_id'
  WHERE event->>'event_type'='shared_aud_usage'
  GROUP BY account;
  RETURN NULL;
END $$;
CREATE TRIGGER fixture_usage_balance AFTER INSERT OR UPDATE OR DELETE ON fixture.usage_event
FOR EACH STATEMENT EXECUTE FUNCTION fixture.refresh_usage_balance();
INSERT INTO fixture.usage_event
SELECT account,metronome_contract_id,day,meter,jsonb_build_object(
 'event_type','shared_aud_usage','transaction_id',account||'-'||meter||'-'||day,
 'customer_id',metronome_customer_id,'timestamp',day||'T00:00:00Z',
 'properties',jsonb_build_object('service',case meter when 'tokens' then 'ai'
 when 'vultr_hour' then 'compute' when 'access_seat' then 'access' else 'storage' end,
 'amount_aud_1e8',amount_e8::text)),
 day=to_char(now() at time zone 'UTC','YYYY-MM-DD')
FROM fixture.meter JOIN console.credit_accounts ON account_id=account;

INSERT INTO console.checkout_orders(id,capability_hash,sku,price_id,created_at,origin,account_id,agent_name,session_id,paid_at)
VALUES ('o-local','h','team-server','price_x',1,'local','c7k2mq','Scout','cs_local',extract(epoch from now())*1000);
INSERT INTO console.credit_topups(id,account_id,created_by,sku,price_id,price_cents,commit_cents,created_at,paid_at,commit_id)
SELECT 'local','c7k2mq','owner','credits','price_local',round(balance*1.1),balance,t,t,'local' FROM (select 5000+sum(cents) balance from console.credit_usage where account_id='c7k2mq') credit cross join (select extract(epoch from now()-interval '30 days')*1000 t) d;
INSERT INTO fixture.service VALUES
('c7k2mq','profile/cus_local','{"name":"Jordan Lee","email":"jordan@example.test","country":"AU","card":{"brand":"Visa","last4":"4242","expMonth":5,"expYear":2031,"createdAt":1789257600000},"previewCard":{"brand":"Mastercard","last4":"4444","expMonth":9,"expYear":2032,"createdAt":1796083200000},"canUpdate":false}'),
('c7k2mq','session/cs_local','{"id":"cs_local","customer":"cus_local","livemode":false,"mode":"subscription","status":"complete","metadata":{"order_id":"o-local"},"subscription":"sub_local"}');
WITH period AS (select extract(epoch from date_trunc('month',now()))::bigint a,extract(epoch from date_trunc('month',now())+interval '1 month')::bigint b),
inv AS (select jsonb_build_object('created',a,'lines',jsonb_build_object('has_more',false,'data',jsonb_build_array(
'{"quantity":1,"livemode":false,"currency":"aud","pricing":{"price_details":{"price":"price_x"}},"parent":{"subscription_item_details":{"subscription":"sub_local","subscription_item":"si_local","proration":false}}}'::jsonb || jsonb_build_object('period',jsonb_build_object('start',a,'end',b)))))
|| '{"id":"in_local","number":"INV-1001","customer":"cus_local","livemode":false,"status":"paid","currency":"aud","amount_paid":5000,"amount_due":5000,"total":5000,"starting_balance":0,"ending_balance":0,"amount_remaining":0,"post_payment_credit_notes_amount":0,"parent":{"subscription_details":{"subscription":"sub_local","metadata":{"order_id":"o-local"}}}}'::jsonb as body from period)
INSERT INTO fixture.service
SELECT 'c7k2mq','subscription/sub_local','{"id":"sub_local","customer":"cus_local","livemode":false,"status":"active","metadata":{"order_id":"o-local"},"items":{"data":[{"id":"si_local","quantity":1,"price":{"id":"price_x"}}]}}'::jsonb || jsonb_build_object('latest_invoice',body) FROM inv
UNION ALL SELECT 'c7k2mq','invoices/cus_local',jsonb_build_object('has_more',false,'data',jsonb_build_array(body)) FROM inv;
INSERT INTO console.account_audit(account_id,actor_uid,action,target,at) VALUES ('c7k2mq','owner','support.end','bbc123',extract(epoch from now())*1000-86400000);
INSERT INTO console.support_tickets(id,account_id,title,state,opened_by,opened_name,source,created_at,updated_at)
SELECT id,'c7k2mq',title,state,'owner','Jordan Lee','console',extract(epoch from now())*1000-(42+delay)*60000,extract(epoch from now())*1000-(6+delay)*60000
FROM (values ('sa00000000','Connecting my laptop','waiting',0),('sa00000001','December invoice','open',600),('sa00000002','Restore a backup','closed',1200)) t(id,title,state,delay);
INSERT INTO console.support_messages(ticket_id,author_uid,author_name,author_kind,body,at)
SELECT id,case when n%2=0 then 'owner' else 'support' end,case when n%2=0 then 'Jordan Lee' else 'Maya' end,case when n%2=0 then 'customer' else 'staff' end,body,created_at+n*720000
FROM console.support_tickets join (values ('sa00000000',0,'Where can I find my paired laptop?'),('sa00000000',1,'Check which agent you paired it with.'),('sa00000000',2,'I found it. Can I use it with both agents?'),('sa00000000',3,'Yes. Pair the laptop again with the second agent selected.'),('sa00000001',0,'Can you help me find a copy of our December invoice?'),('sa00000002',0,'Where can I check when my agent was last backed up?'),('sa00000002',1,'Open Agents and select the backup icon on the agent card.'),('sa00000002',2,'Found it, thank you!')) t(id,n,body) using(id);
INSERT INTO console.box_backups(box_id,state,points,reported_at) SELECT id,'on','[]',extract(epoch from last_backup)*1000 FROM fixture.agent where last_backup is not null;
COMMIT;
