# Only the personal project mounts this initializer. The provider key can
# list every bank. Filter before Sure persists even unlinked accounts.
require "digest/sha2"
require "json"

module PersonalRedbarkBoundary
  class Denied < StandardError; end
  BANKS = ["ubank", "ing australia"].freeze

  def list_connections
    personal_connections.values
  end

  def list_accounts
    @personal_pairs = nil
    connections = personal_connections
    rows = super
    raise Denied unless rows.map { |r| r[:id].to_s }.uniq.size == rows.size
    selected = rows.select do |row|
      link = connections[row[:connectionId].to_s]
      next false unless link

      raise Denied unless bank_name(link) == bank_name(row) && !row[:id].to_s.empty?
      true
    end
    # Stop before pruning when either institution is missing.
    raise Denied unless selected.map { |r| bank_name(r) }.uniq.sort == BANKS.sort

    pin_accounts(selected)
    @personal_pairs = selected.to_h { |r| [r[:id].to_s, r[:connectionId].to_s] }
    selected
  end

  def get_balances(account_ids:)
    ids = checked_ids(account_ids)
    checked_rows(super(account_ids: ids), ids)
  end

  def get_account_details(account_ids:)
    ids = checked_ids(account_ids)
    checked_rows(super(account_ids: ids), ids)
  end

  def get_transactions(connection_id:, account_id:, **options)
    ids = checked_ids([account_id])
    raise Denied unless @personal_pairs.fetch(ids.first) == connection_id.to_s

    checked_rows(super, ids)
  end

  private

  def pin_accounts(rows)
    identities = rows.map { |r| [bank_name(r), r[:connectionId].to_s, r[:id].to_s] }.sort
    fingerprint = Digest::SHA256.hexdigest(JSON.generate(identities))
    path = Rails.root.join("storage", ".personal-redbark.sha256")
    begin
      File.open(path, File::WRONLY | File::CREAT | File::EXCL, 0o600) do |file|
        file.write(fingerprint)
        file.fsync
      end
    rescue Errno::EEXIST
      raise Denied unless File.read(path) == fingerprint
    end
  end

  def bank_name(row)
    name = row[:institutionName].to_s.strip.downcase
    name == "ing bank (australia) ltd" ? "ing australia" : name
  end

  def personal_connections
    @personal_connections ||= begin
      rows = method(:list_connections).super_method.call
      raise Denied unless rows.map { |r| r[:id].to_s }.uniq.size == rows.size

      approved = rows.select { |r| BANKS.include?(bank_name(r)) }
      raise Denied unless approved.map { |r| bank_name(r) }.sort == BANKS.sort
      raise Denied if approved.any? { |r| r[:id].to_s.empty? }

      approved.to_h { |r| [r[:id].to_s, r] }
    end
  end

  def checked_ids(request)
    list_accounts unless @personal_pairs
    ids = Array(request).map(&:to_s)
    raise Denied unless (ids - @personal_pairs.keys).empty?

    ids
  end

  def checked_rows(rows, ids)
    raise Denied unless rows.is_a?(Array) && rows.all? { |r| ids.include?(r[:accountId].to_s) }

    rows
  end
end

Rails.application.config.to_prepare do
  Provider::Redbark.prepend(PersonalRedbarkBoundary) unless Provider::Redbark < PersonalRedbarkBoundary
end
