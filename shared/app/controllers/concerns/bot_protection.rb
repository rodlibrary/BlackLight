# frozen_string_literal: true

# Protects the costly search pages from crawlers without closing record pages.
# Added to CatalogController (and the Digital Collections MapController) by
# config/initializers/bot_protection.rb. Settings: BotProtectionRules and
# docs/bot-traffic.md.
#
# - Refuses runaway searches (400): very deep result pages, too many filters,
#   deep paging through a facet's values.
# - Rate-limits searches per network (429), using the Rails cache, exempting
#   BOT_TRUSTED_NETWORKS. Record pages and the home page are never counted.
# - Caps "per page" and how long Solr may spend on one search.
# - Tells search engines not to index search result pages (X-Robots-Tag).
module BotProtection
  extend ActiveSupport::Concern

  included do
    rules = BotProtectionRules.current

    if respond_to?(:blacklight_config)
      config = blacklight_config
      config.max_per_page = [config.max_per_page, rules.max_per_page].min
      config.per_page = config.per_page.select { |n| n <= config.max_per_page }.presence || [config.max_per_page]
      config.default_solr_params = config.default_solr_params.merge(timeAllowed: rules.solr_time_allowed)
    end

    before_action :refuse_runaway_searches, only: %i[index facet]
    if rules.rate_limited?
      rate_limit to: rules.rate_limit, within: 1.minute, name: 'searches',
                 by: :bot_protection_client_key, with: :bot_protection_too_many,
                 only: %i[index facet], if: :bot_protection_counted?
    end
    after_action :mark_search_results_noindex, only: :index
  end

  private

  def bot_protection_rules = BotProtectionRules.current

  def bot_protection_params = params.to_unsafe_h

  def refuse_runaway_searches
    reason = bot_protection_rules.refusal(bot_protection_params, action_name)
    return unless reason

    response.set_header('X-Robots-Tag', 'noindex, nofollow')
    render plain: reason, status: :bad_request
  end

  def bot_protection_counted?
    bot_protection_rules.search_request?(bot_protection_params, action_name) &&
      !bot_protection_rules.trusted?(request.remote_ip)
  end

  def bot_protection_client_key = bot_protection_rules.client_key(request.remote_ip)

  def bot_protection_too_many
    response.set_header('Retry-After', '60')
    response.set_header('X-Robots-Tag', 'noindex, nofollow')
    render plain: 'Too many searches from your network in the last minute. Please wait a minute and try again. ' \
                  "If you need many records at once, contact #{bot_protection_rules.contact}.",
           status: :too_many_requests
  end

  def mark_search_results_noindex
    return unless bot_protection_rules.search_request?(bot_protection_params, action_name)

    response.set_header('X-Robots-Tag', 'noindex, follow')
  end
end
