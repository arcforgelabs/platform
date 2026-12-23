# Run only in the kit's private Chatwoot namespace.
abort unless ENV.fetch('FRONTEND_URL') == 'http://127.0.0.1:32900'
password = STDIN.readline.strip
user = User.find_or_initialize_by(email: 'support@example.com')
if user.new_record?
  user.name = 'Support Lab'
  user.password = password
  user.skip_confirmation!
  user.save!
end
account = Account.find_or_create_by!(name: 'Platform Lab')
account.account_users.find_or_create_by!(user: user) { |u| u.role = :administrator }
inbox = account.inboxes.find_by(name: 'Platform API')
unless inbox
  channel = Channel::Api.create!(account: account, hmac_mandatory: true)
  inbox = account.inboxes.create!(name: 'Platform API', channel: channel)
end
abort unless inbox.channel.hmac_mandatory?
inbox.inbox_members.find_or_create_by!(user: user)
# Two distinct human test identities. Their tokens are only for the local test driver.
staff = %w[Avery Morgan].map do |name|
  agent = User.find_or_initialize_by(email: "#{name.downcase}@example.invalid")
  if agent.new_record?
    agent.name = "#{name} Lab"
    agent.password = "Ll1!#{SecureRandom.hex(24)}"
    agent.skip_confirmation!
    agent.save!
  end
  account.account_users.find_or_create_by!(user: agent) { |u| u.role = :agent }
  inbox.inbox_members.find_or_create_by!(user: agent)
  {id: agent.id, name: agent.name, token: agent.access_token.token}
end
portal = account.portals.find_or_create_by!(slug: 'lab') do |p|
  p.name = 'Support Lab'
  p.config = { 'default_locale' => 'en', 'allowed_locales' => ['en'] }
end
category = portal.categories.find_or_create_by!(slug: 'setup') do |c|
  c.name = 'Setup'
  c.locale = 'en'
  c.account_id = account.id
end
portal.articles.find_or_create_by!(slug: 'pair') do |a|
  a.title = 'Pairing code'
  a.content = 'Open Devices and select Pair. Enter LAB-765432.'
  a.author = user
  a.locale = 'en'
  a.category = category
  a.status = :published
end
{
  'requests' => ['Opening a new support request', 'Open Support and choose New request. Describe the problem and include any error message. Leave out passwords and secret keys.'],
  'review' => ['Private notes and customer replies', 'Support Lab drafts appear as private notes in Chatwoot. Only staff can review them. Customers see their own messages and public staff replies in Platform.']
}.each do |slug, (title, content)|
  portal.articles.find_or_create_by!(slug: slug) do |a|
    a.assign_attributes(title: title, content: content, author: user, locale: 'en', category: category, status: :published)
  end
end
hook = account.webhooks.find_or_initialize_by(url: 'http://127.0.0.1:32902/webhooks/chatwoot')
hook.update!(subscriptions: %w[message_created message_updated conversation_status_changed])
::Redis::Alfred.delete(::Redis::Alfred::CHATWOOT_INSTALLATION_ONBOARDING)
puts 'LAB_CONFIG=' + {staff:staff,webhookSecret:hook.secret,accountId:account.id,inboxId:inbox.id,token:user.access_token.token,identityKey:inbox.channel.hmac_token}.to_json
