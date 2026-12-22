# frozen_string_literal: true

require 'uri'

# Splits plain configuration text (such as visit_note in repositories.yml)
# into text and links, so it can be shown with clickable links without ever
# trusting it as HTML. Recognizes:
#
#   [link text](https://example.edu/page)   a link with descriptive text
#   https://example.edu/page                 a bare web address
#   someone@example.edu                      an email address
#
# Only absolute http(s) addresses become links; anything else stays text.
class LinkedText
  Segment = Struct.new(:text, :href) do
    def link? = !href.nil?
  end

  # Trailing punctuation after a bare address belongs to the sentence.
  BARE_URL = %r{https?://[^\s<>()\[\]]*[^\s<>()\[\].,;:!?'"]}
  PATTERN = /
    \[(?<label>[^\]\n]+)\]\((?<href>[^)\s]+)\) |
    (?<url>#{BARE_URL}) |
    (?<email>[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})
  /x

  def self.segments(text)
    text = text.to_s
    out = []
    last = 0
    text.scan(PATTERN) do
      m = Regexp.last_match
      out << Segment.new(text[last...m.begin(0)], nil) if m.begin(0) > last
      out << segment_for(m)
      last = m.end(0)
    end
    out << Segment.new(text[last..], nil) if last < text.length
    out
  end

  def self.segment_for(match)
    if match[:label]
      web?(match[:href]) ? Segment.new(match[:label], match[:href]) : Segment.new(match[0], nil)
    elsif match[:url]
      Segment.new(match[:url], match[:url])
    else
      Segment.new(match[:email], "mailto:#{match[:email]}")
    end
  end

  def self.web?(href)
    uri = URI.parse(href)
    uri.is_a?(URI::HTTP) && !uri.host.to_s.empty?
  rescue URI::InvalidURIError
    false
  end
end
