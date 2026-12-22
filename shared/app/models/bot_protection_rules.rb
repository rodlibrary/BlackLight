# frozen_string_literal: true

require 'ipaddr'

# Plain-Ruby rules behind BotProtection (the controller concern), kept free of
# Rails so they can be unit tested (test/shared/bot_protection_rules_test.rb).
#
# The expensive requests on a discovery site are searches, especially crawlers
# walking every combination of facet values. Item and collection pages are cheap
# and should stay open to people and search engines. So these rules:
#
# - refuse runaway searches: very deep result pages, piles of filters, and deep
#   paging through a facet's values;
# - rate-limit searches (not record pages) per network, exempting trusted networks
#   such as campus;
# - write robots.txt, which keeps polite crawlers out of search URLs and points
#   them at the sitemap.
#
# Every setting comes from an environment variable with a default (see DEFAULTS
# and docs/bot-traffic.md). BOT_PROTECTION=off turns the refusals and rate limit off.
class BotProtectionRules
  DEFAULTS = {
    'BOT_PROTECTION' => 'on',
    'BOT_MAX_PAGE' => '50',             # deepest results page served (10 per page: result 500)
    'BOT_MAX_PER_PAGE' => '50',         # largest "per page" choice
    'BOT_MAX_FILTERS' => '12',          # facet values selected at once
    'BOT_MAX_FACET_PAGE' => '20',       # deepest page of a facet's "more" list
    'BOT_RATE_LIMIT' => '60',           # searches per minute from one network; 0 turns the limit off
    'BOT_SOLR_TIME_ALLOWED' => '5000',  # milliseconds Solr may spend on one search
    'BOT_TRUSTED_NETWORKS' => '',       # comma-separated CIDR ranges never rate-limited (campus, harvesters)
    'BOT_ROBOTS_BLOCK_AGENTS' => '',    # comma-separated crawler names to disallow entirely in robots.txt
    'BOT_CONTACT' => 'the library'      # who to contact, shown on refusal pages
  }.freeze

  # Paths robots.txt keeps crawlers out of. Record pages (/catalog/:id) and the
  # home page stay crawlable; search results, facet lists, exports and other
  # costly or endless pages don't.
  DISALLOW = [
    '/catalog?', '/catalog.', '/catalog/facet', '/catalog/range_limit', '/catalog/opensearch',
    '/advanced', '/map', '/suggest', '/*.mods$', '/*.dc$', '/*.json$', '/*/hierarchy',
    '/*/collection_context'
  ].freeze
  SEARCH_KEYS = %w[q f f_inclusive range bbox].freeze

  attr_reader :max_page, :max_per_page, :max_filters, :max_facet_page, :rate_limit,
              :solr_time_allowed, :trusted_networks, :blocked_agents, :contact

  def self.current
    @current ||= new(ENV)
  end

  def initialize(env = ENV)
    get = ->(key) { (env[key].to_s.strip.empty? ? DEFAULTS[key] : env[key]).to_s.strip }
    @enabled = !%w[off false 0 no].include?(get.call('BOT_PROTECTION').downcase)
    @max_page = get.call('BOT_MAX_PAGE').to_i
    @max_per_page = get.call('BOT_MAX_PER_PAGE').to_i
    @max_filters = get.call('BOT_MAX_FILTERS').to_i
    @max_facet_page = get.call('BOT_MAX_FACET_PAGE').to_i
    @rate_limit = get.call('BOT_RATE_LIMIT').to_i
    @solr_time_allowed = get.call('BOT_SOLR_TIME_ALLOWED').to_i
    @trusted_networks = list(get.call('BOT_TRUSTED_NETWORKS')).filter_map { |cidr| parse_network(cidr) }
    @blocked_agents = list(get.call('BOT_ROBOTS_BLOCK_AGENTS'))
    @contact = get.call('BOT_CONTACT')
  end

  def enabled? = @enabled

  def rate_limited? = enabled? && rate_limit.positive?

  # True for a client inside BOT_TRUSTED_NETWORKS.
  def trusted?(ip)
    addr = IPAddr.new(ip.to_s)
    trusted_networks.any? { |net| net.family == addr.family && net.include?(addr) }
  rescue IPAddr::Error
    false
  end

  # What a rate limit counts by: the client's /24 (IPv4) or /48 (IPv6) network,
  # since crawlers often spread one job across many neighbouring addresses.
  def client_key(ip)
    addr = IPAddr.new(ip.to_s)
    prefix = addr.ipv4? ? 24 : 48
    "#{addr.mask(prefix)}/#{prefix}"
  rescue IPAddr::Error
    ip.to_s
  end

  # A search, as opposed to the home page or a record page: what the rate limit counts.
  def search_request?(params, action)
    return true if %w[facet].include?(action.to_s)
    return false unless action.to_s == 'index'

    SEARCH_KEYS.any? { |key| present?(params[key]) }
  end

  # A message explaining why the request is refused, or nil to serve it.
  def refusal(params, action)
    return nil unless enabled?

    if action.to_s == 'index' && params['page'].to_i > max_page
      return "Results past page #{max_page} aren't available. Narrow your search with more words or filters, " \
             "or contact #{contact} if you need the full set."
    end
    if filter_count(params) > max_filters
      return "Searches with more than #{max_filters} filters aren't available. Remove some filters and try again."
    end
    if action.to_s == 'facet' && params['facet.page'].to_i > max_facet_page
      return "This list stops at page #{max_facet_page}. Search for the value you need instead."
    end

    nil
  end

  def filter_count(params)
    %w[f f_inclusive].sum do |key|
      value = params[key]
      next 0 unless value.is_a?(Hash)

      value.values.sum { |v| v.is_a?(Hash) ? v.size : Array(v).size }
    end
  end

  def robots_txt(base_url)
    lines = []
    blocked_agents.each { |agent| lines.push("User-agent: #{agent}", 'Disallow: /', '') }
    lines << 'User-agent: *'
    lines.concat(DISALLOW.map { |path| "Disallow: #{path}" })
    lines.push('', "Sitemap: #{base_url.to_s.chomp('/')}/sitemap.xml", '')
    lines.join("\n")
  end

  private

  def list(value) = value.split(',').map(&:strip).reject(&:empty?)

  def parse_network(cidr)
    IPAddr.new(cidr)
  rescue IPAddr::Error
    nil
  end

  def present?(value)
    case value
    when nil then false
    when String then !value.strip.empty?
    when Hash, Array then !value.empty?
    else true
    end
  end
end
