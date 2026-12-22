# frozen_string_literal: true

# /robots.txt, written per request so the Sitemap line carries the site's own
# address. Keeps polite crawlers out of search URLs (BotProtectionRules::DISALLOW)
# and points them at /sitemap.xml instead.
class RobotsController < ActionController::Base
  def show
    expires_in 1.day, public: true
    render plain: BotProtectionRules.current.robots_txt(request.base_url)
  end
end
