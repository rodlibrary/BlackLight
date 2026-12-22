# frozen_string_literal: true

# Adds BotProtection to the search controllers once they are loaded, after
# their own Blacklight configuration (so the per-page cap and Solr time limit
# apply on top of it). Runs again on each code reload in development.
# Settings: BotProtectionRules and docs/bot-traffic.md.
Rails.application.config.to_prepare do
  %w[CatalogController MapController].each do |name|
    controller = name.safe_constantize
    controller.include(BotProtection) if controller && !(controller < BotProtection)
  end
end
