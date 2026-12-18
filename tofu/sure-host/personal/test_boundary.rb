# Standalone provider contract. No network, credentials or Rails database.
require "tmpdir"
require "pathname"
require "fileutils"

module Rails
  ROOT = Pathname(Dir.mktmpdir)
  ROOT.join("storage").mkdir
  at_exit { FileUtils.remove_entry_secure(ROOT.to_s) }
  def self.root = ROOT
  def self.application = self
  def self.config = self
  def self.to_prepare = yield
end

class Provider
  class Redbark
    attr_accessor :mix, :missing, :conflict, :duplicate, :new_account, :ing_name

    def list_connections
      rows = ["ubank", "ING Australia", "NAB", "Wise", "Unknown"].map.with_index do |bank, id|
        { id: "bank-#{id}", institutionName: bank }
      end
      rows[1][:institutionName] = ing_name if ing_name
      rows << rows.first if duplicate
      rows
    end

    def list_accounts
      rows = ["ubank", "ING Australia", "NAB", "Wise", "Unknown"].map.with_index do |bank, id|
        { id: id.to_s, connectionId: "bank-#{id}", institutionName: bank }
      end
      rows.first[:institutionName] = "NAB" if conflict
      rows << rows.first.merge(id: "extra") if new_account
      rows.drop(missing ? 1 : 0)
    end

    def get_balances(account_ids:) = account_ids.map { |id| { accountId: mix ? "3" : id } }
    def get_account_details(account_ids:) = get_balances(account_ids: account_ids)
    def get_transactions(connection_id:, account_id:, **options) = [{ accountId: mix ? "2" : account_id }]
  end
end

require_relative "redbark_boundary"

def denied
  yield
  abort "Expected an isolation refusal"
rescue PersonalRedbarkBoundary::Denied
  true
end

client = Provider::Redbark.new
abort unless client.list_accounts.map { |r| r[:id] } == ["0", "1"]
abort unless client.list_connections.map { |r| r[:id] } == ["bank-0", "bank-1"]
alias_client = Provider::Redbark.new
alias_client.ing_name = "ING BANK (Australia) Ltd"
abort unless alias_client.list_accounts.map { |r| r[:id] } == ["0", "1"]
unknown = Provider::Redbark.new
unknown.ing_name = "ING BANK (Australia) Ltd Other"
denied { unknown.list_accounts }
[:duplicate, :missing, :conflict, :new_account].each do |fault|
  broken = Provider::Redbark.new
  broken.public_send("#{fault}=", true)
  denied { broken.list_accounts }
end
[:get_balances, :get_account_details].each do |operation|
  client.mix = false
  client.public_send(operation, account_ids: ["0", "1"])
  denied { client.public_send(operation, account_ids: ["0", "2", "3"]) }
  client.mix = true
  denied { client.public_send(operation, account_ids: ["0"]) }
end
denied { client.get_transactions(connection_id: "bank-0", account_id: "0") }
client.mix = false
client.get_transactions(connection_id: "bank-1", account_id: "1", include_pending: true)
denied { client.get_transactions(connection_id: "bank-1", account_id: "0") }
denied { client.get_transactions(connection_id: "bank-2", account_id: "2") }

class Household
  prepend PersonalRedbarkBoundary
  def get_transactions(connection_id:, account_id:, **options) = [{ accountId: account_id }]
  attr_accessor :second, :changed, :third

  def list_connections
    rows = Provider::Redbark.new.method(__method__).super_method.call
    rows << rows[1].merge(id: "second") if second
    rows << rows[1].merge(id: "third") if third
    rows.reverse
  end

  def list_accounts
    rows = Provider::Redbark.new.method(__method__).super_method.call
    rows << rows.first.merge(id: "u2") << rows.first.merge(id: "u3")
    rows[1].merge!(name: "ING Australia Orange Everyday", accountNumber: "****1111")
    rows << rows[1].merge(id: "joint", accountNumber: "****2222")
    if second
      rows << rows[1].merge(id: "copy1", connectionId: "second")
      rows << rows[-2].merge(id: "copy2", connectionId: "second")
      rows << rows.last.merge(id: "save", name: "ING Australia Savings Maximiser", accountNumber: "****3333")
    end
    changed&.call(rows)
    rows.reverse
  end
end

base = Rails.root.join("storage", ".personal-redbark.sha256")
base.delete
def household
  Household.new.tap { |h| h.second = true }
end
denied { household.list_accounts }
original = Household.new.list_accounts
pin = base.read
[
  ->(r) { r.last[:name] = "Unknown" },
  ->(r) { r.last[:accountNumber] = nil },
  ->(r) { r.last[:accountNumber] = "1111" },
  ->(r) { r[-2][:accountNumber] = "4444" },
  ->(r) { r.delete_at(-2) },
  ->(r) { r.first[:id] = "replacement" },
  ->(r) { r << r.last.merge(id: "unexpected") }
].each do |fault|
  h = household
  h.changed = fault
  denied { h.list_accounts }
end
denied { household.tap { |h| h.third = true }.list_accounts }
h = household
abort unless h.list_accounts.map { |r| r[:id] } == original.map { |r| r[:id] } + ["save"]
abort unless base.read == pin
h.get_transactions(connection_id: "second", account_id: "save")
denied { h.get_transactions(connection_id: "bank-1", account_id: "save") }
denied { h.get_balances(account_ids: ["copy1"]) }
denied { h.get_account_details(account_ids: ["copy2"]) }
denied { Household.new.list_accounts }
denied { household.tap { |c| c.changed = ->(r) { r.last[:id] = "other" } }.list_accounts }
abort unless household.list_accounts.size == 6
puts "Personal Redbark boundary passed"
