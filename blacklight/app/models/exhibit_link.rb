# frozen_string_literal: true

require 'uri'

# A link to a digital exhibit (Omeka S) that features a record. The ingest stores each one in
# exhibit_ssim as "Title|URL" (ingest/omeka/exhibits.py, ingest/core.py#exhibit_values).
ExhibitLink = Struct.new(:title, :url, :count) do
  # The link, or nil for a value without a title or an http(s) URL.
  def self.parse(value, count = nil)
    title, sep, url = value.to_s.rpartition('|')
    return nil if sep.empty? || title.strip.empty?

    uri = URI.parse(url.strip)
    return nil unless %w[http https].include?(uri.scheme) && uri.host

    new(title.strip, url.strip, count)
  rescue URI::InvalidURIError
    nil
  end

  def self.list(values)
    Array(values).filter_map { |v| parse(v) }.uniq(&:url)
  end

  # Solr's flat facet list ["Title|URL", 12, ...] as links with item counts, most items first.
  def self.from_facet(flat)
    Array(flat).each_slice(2).filter_map { |value, n| parse(value, n.to_i) if n.to_i.positive? }
               .sort_by { |l| [-l.count, l.title.downcase] }
  end
end
