# frozen_string_literal: true

# Unit tests for the shared bot-protection rules and sitemap builder, outside Rails.
# Run: ruby test/shared/bot_protection_rules_test.rb
require 'minitest/autorun'

ROOT = File.expand_path('../..', __dir__)
require File.join(ROOT, 'shared/app/models/bot_protection_rules')
require File.join(ROOT, 'shared/app/models/sitemap_xml')

class BotProtectionRulesTest < Minitest::Test
  def rules(env = {}) = BotProtectionRules.new(env)

  def test_defaults
    r = rules
    assert r.enabled?
    assert r.rate_limited?
    assert_equal [50, 50, 12, 20, 60, 5000], [r.max_page, r.max_per_page, r.max_filters, r.max_facet_page,
                                             r.rate_limit, r.solr_time_allowed]
  end

  def test_switches_off
    refute rules('BOT_PROTECTION' => 'off').enabled?
    refute rules('BOT_PROTECTION' => 'off').rate_limited?
    refute rules('BOT_RATE_LIMIT' => '0').rate_limited?
    assert_nil rules('BOT_PROTECTION' => 'off').refusal({ 'page' => '999' }, 'index')
  end

  def test_search_requests_are_searches_not_record_or_home_pages
    r = rules
    assert r.search_request?({ 'q' => 'flood' }, 'index')
    assert r.search_request?({ 'f' => { 'subject_ssim' => ['Floods'] } }, 'index')
    assert r.search_request?({}, 'facet')
    refute r.search_request?({}, 'index')                      # home page
    refute r.search_request?({ 'q' => '  ' }, 'index')
    refute r.search_request?({ 'q' => 'flood' }, 'show')       # record page
  end

  def test_refuses_deep_pages_many_filters_and_deep_facet_paging
    r = rules
    assert_nil r.refusal({ 'q' => 'x', 'page' => '50' }, 'index')
    assert_match(/past page 50/, r.refusal({ 'q' => 'x', 'page' => '51' }, 'index'))
    many = { 'f' => { 'a' => %w[1 2 3 4 5 6 7], 'b' => %w[1 2 3 4 5 6] } }
    assert_equal 13, r.filter_count(many)
    assert_match(/more than 12 filters/, r.refusal(many, 'index'))
    assert_nil r.refusal({ 'facet.page' => '20' }, 'facet')
    assert_match(/stops at page 20/, r.refusal({ 'facet.page' => '21' }, 'facet'))
  end

  def test_filter_count_includes_inclusive_filters
    assert_equal 3, rules.filter_count({ 'f' => { 'a' => ['1'] }, 'f_inclusive' => { 'b' => %w[1 2] } })
    assert_equal 0, rules.filter_count({ 'f' => 'junk' })
  end

  def test_client_key_groups_neighbouring_addresses
    r = rules
    assert_equal '203.0.113.0/24', r.client_key('203.0.113.77')
    assert_equal r.client_key('203.0.113.1'), r.client_key('203.0.113.254')
    assert_equal '2001:db8:abcd::/48', r.client_key('2001:db8:abcd:12::1')
    assert_equal 'not-an-ip', r.client_key('not-an-ip')
  end

  def test_trusted_networks
    r = rules('BOT_TRUSTED_NETWORKS' => '198.51.100.0/24, 2001:db8::/32, bogus')
    assert r.trusted?('198.51.100.9')
    assert r.trusted?('2001:db8:1::5')
    refute r.trusted?('203.0.113.9')
    refute r.trusted?('garbage')
    assert_equal 2, r.trusted_networks.size
  end

  def test_robots_txt
    txt = rules('BOT_ROBOTS_BLOCK_AGENTS' => 'GPTBot, CCBot').robots_txt('https://dc.example.edu/')
    assert_includes txt, "User-agent: GPTBot\nDisallow: /\n"
    assert_includes txt, "User-agent: *\nDisallow: /catalog?\n"
    assert_includes txt, 'Sitemap: https://dc.example.edu/sitemap.xml'
    refute_match(%r{^Disallow: /catalog/$}, txt)   # record pages stay crawlable
    refute_includes rules.robots_txt('https://x.edu'), 'GPTBot'
  end
end

class SitemapXmlTest < Minitest::Test
  def test_index_and_urlset
    idx = SitemapXml.index(['https://x.edu/sitemap/0.xml'])
    assert_includes idx, '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
    assert_includes idx, '<loc>https://x.edu/sitemap/0.xml</loc>'
    set = SitemapXml.urlset([['https://x.edu/catalog/a&b', '2026-12-22T10:00:00Z'], ['https://x.edu/catalog/c', nil]])
    assert_includes set, '<url><loc>https://x.edu/catalog/a&amp;b</loc><lastmod>2026-12-22</lastmod></url>'
    assert_includes set, '<url><loc>https://x.edu/catalog/c</loc></url>'
  end
end
