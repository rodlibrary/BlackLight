# frozen_string_literal: true

# Unit test for ExhibitLink (links to Omeka S digital exhibits), outside Rails.
# Run: ruby test/blacklight/exhibit_link_test.rb
require 'minitest/autorun'

ROOT = File.expand_path('../..', __dir__)
require File.join(ROOT, 'blacklight/app/models/exhibit_link')

class ExhibitLinkTest < Minitest::Test
  URL = 'https://exhibits.example.edu/s/flood-1952'

  def test_parses_title_and_url
    link = ExhibitLink.parse("Rising Waters: The 1952 Flood|#{URL}")
    assert_equal 'Rising Waters: The 1952 Flood', link.title
    assert_equal URL, link.url
  end

  def test_rejects_missing_or_unsafe_parts
    assert_nil ExhibitLink.parse(URL)
    assert_nil ExhibitLink.parse("|#{URL}")
    assert_nil ExhibitLink.parse('Bad|javascript:alert(1)')
    assert_nil ExhibitLink.parse('Relative|/s/flood')
    assert_nil ExhibitLink.parse('Broken|http://exa mple.edu')
  end

  def test_list_drops_bad_values_and_duplicates
    links = ExhibitLink.list(["A|#{URL}", "A again|#{URL}", 'B|ftp://x.edu/y', "C|#{URL}-2"])
    assert_equal %w[A C], links.map(&:title)
  end

  def test_facet_counts_sort_by_items_then_title
    links = ExhibitLink.from_facet(["Campus at 150|#{URL}-c", 3, "Rising Waters|#{URL}", 12, "Alumni|#{URL}-a", 3,
                                    "Empty|#{URL}-e", 0])
    assert_equal [['Rising Waters', 12], ['Alumni', 3], ['Campus at 150', 3]], links.map { |l| [l.title, l.count] }
  end
end
