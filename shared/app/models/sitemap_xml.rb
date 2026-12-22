# frozen_string_literal: true

require 'cgi'

# Builds sitemaps (https://www.sitemaps.org/protocol.html) as strings. Plain
# Ruby, so it can be unit tested outside Rails.
module SitemapXml
  NS = 'http://www.sitemaps.org/schemas/sitemap/0.9'

  def self.index(urls)
    body = urls.map { |url| "  <sitemap><loc>#{CGI.escapeHTML(url)}</loc></sitemap>\n" }.join
    %(<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="#{NS}">\n#{body}</sitemapindex>\n)
  end

  # entries: [url, lastmod] pairs; lastmod may be nil or an ISO 8601 time.
  def self.urlset(entries)
    body = entries.map do |url, lastmod|
      mod = lastmod.to_s.empty? ? '' : "<lastmod>#{CGI.escapeHTML(lastmod.to_s[0, 10])}</lastmod>"
      "  <url><loc>#{CGI.escapeHTML(url)}</loc>#{mod}</url>\n"
    end.join
    %(<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="#{NS}">\n#{body}</urlset>\n)
  end
end
