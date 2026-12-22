BEGIN;
CREATE SCHEMA fixture;
-- Local substitutes for the directory, KV, gateway and service providers.
CREATE TABLE fixture.org(id text primary key, name text, shadow text);
INSERT INTO fixture.org VALUES ('c7k2mq','North Shore','test:c7k2mq:cus_local'),('c235hc','Studio',null);
CREATE TABLE fixture.person(uid text primary key, first text, last text, email text);
INSERT INTO fixture.person VALUES ('owner','Jordan','Lee','jordan@example.test'),('member','Alex','Chen','alex@example.test');
CREATE TABLE fixture.membership(account text references fixture.org,uid text references fixture.person,role text,primary key(account,uid));
INSERT INTO fixture.membership VALUES ('c7k2mq','owner','owner'),('c235hc','owner','owner'),('c7k2mq','member','member');
CREATE TABLE fixture.viewer(mode text primary key,uid text references fixture.person,staff boolean,pilot boolean,only_org text references fixture.org,unassigned boolean);
INSERT INTO fixture.viewer VALUES ('team','owner',false,false,null,false),('solo','owner',false,false,'c7k2mq',false),('connected','owner',false,true,'c7k2mq',false),('new','owner',false,false,null,true),('staff','owner',true,false,null,false),('member','member',false,false,null,false);
CREATE TABLE fixture.agent(account text references fixture.org,id text primary key,label text,palette text,status text,users text[],metrics jsonb,retention int,last_backup timestamptz);
INSERT INTO fixture.agent VALUES
('c7k2mq','bbc123','Scout','red','online','{member}','{"cpuPercent":18,"memoryBytes":4294967296,"storageBytes":25769803776}',7,now()-interval '2 hours'),
('c7k2mq','bef456','Luna','blue',null,'{}','{"cpuPercent":24,"memoryBytes":4294967296,"storageBytes":25769803776}',7,now()-interval '2 hours');
CREATE TABLE fixture.session(agent text references fixture.agent,uid text references fixture.person,at_ms bigint,status text);
INSERT INTO fixture.session SELECT id,'owner',extract(epoch from now())*1000-3600000,'completed' FROM fixture.agent;
INSERT INTO fixture.session
SELECT id,'owner',extract(epoch from now())*1000-i::bigint*86400000-n*3600000,'completed'
FROM fixture.agent CROSS JOIN generate_series(8,29) i CROSS JOIN LATERAL generate_series(1,1+(i*7)%5) n
WHERE account='c7k2mq' AND id='bbc123' AND i%6<>0;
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
('c7k2mq','local-gateways','[]'),('c235hc','local-gateways','[]');
-- Proposed provider snapshots are deliberately outside the console schema.
CREATE TABLE fixture.funding(account text primary key references fixture.org,wallet jsonb,rate jsonb);
INSERT INTO fixture.funding VALUES ('c7k2mq',
'{"currency":"AUD","revision":"wallet-1","prepaidE8":5000000000,"heldE8":200000000,"settledNotPostedE8":50000000,"purchaseOptions":{"minimumCents":500,"maximumCents":86956521,"feeBps":1500,"presetsCents":[2000,5000,10000]}}',
'{"currency":"AUD","revision":"quote-1","sku":"standard","region":"syd","hourlyE8":11628000,"minimumHoldE8":11628000,"monthlyHours":730,"supplierPriceVersion":"price-1","fxVersion":"fx-1"}');
UPDATE fixture.funding SET wallet=wallet||jsonb_build_object('included',jsonb_build_object(
'name','Team','used',420000,'limit',1000000,'reset',extract(epoch from date_trunc('week',now())+interval '7 days')*1000)) WHERE account='c7k2mq';
INSERT INTO console.credit_usage(transaction_id,account_id,kind,cents,created_at,sent_at)
SELECT 'bbc123-'||to_char(now()-(7-i)*interval '1 day','YYYY-MM-DD'),'c7k2mq','claw_day',cost,extract(epoch from now())*1000-(7-i)*86400000,case when i<7 then extract(epoch from now())*1000-(7-i)*86400000 end FROM unnest(array[239,251,233,256,274,279,260]) WITH ORDINALITY t(cost,i);

INSERT INTO console.billing_usage(account_id,event_id,service_day,service,amount_minor,units,pending)
SELECT 'c7k2mq',service||i,to_char(now() at time zone 'UTC' - i*interval '1 day','YYYY-MM-DD'),service,
case when service='tokens' then cents else 9 end, case when service='tokens' then cents*1200 else 1 end,0
FROM generate_series(0,29) i CROSS JOIN (values ('tokens'),('backups')) v(service)
CROSS JOIN LATERAL (select 25+(i*53+i*i*3)%135 as cents) rates;
INSERT INTO console.checkout_orders(id,capability_hash,sku,price_id,created_at,origin,account_id,agent_name,session_id,paid_at)
VALUES ('o-local','h','team-server','price_x',1,'local','c7k2mq','Scout','cs_local',extract(epoch from now())*1000);
INSERT INTO console.credit_topups(id,account_id,created_by,sku,price_id,price_cents,commit_cents,created_at,paid_at,commit_id)
SELECT 'local','c7k2mq','owner','credits','price_local',7471,6792,t,t,'local' FROM (select extract(epoch from now()-interval '30 days')*1000 t) d;
INSERT INTO fixture.service VALUES
('c7k2mq','profile/cus_local','{"name":"Jordan Lee","email":"jordan@example.test","country":"AU","card":{"brand":"Visa","last4":"4242"},"canUpdate":false}'),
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
