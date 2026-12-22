# frozen_string_literal: true

# Unit test for LinkedText (clickable links in visit_note), outside Rails.
# Run: ruby test/arclight/linked_text_test.rb
require 'minitest/autorun'
require 'uri'

ROOT = File.expand_path('../..', __dir__)
require File.join(ROOT, 'arclight/app/models/linked_text')

class LinkedTextTest < Minitest::Test
  def pairs(text)
    LinkedText.segments(text).map { |s| [s.text, s.href] }
  end

  def test_markdown_style_link_bare_url_and_email
    text = 'See the [hours page](https://scua.example.edu/hours). Book at https://cal.example.edu/scua, ' \
           'or email archives@example.edu.'
    assert_equal [
      ['See the ', nil],
      ['hours page', 'https://scua.example.edu/hours'],
      ['. Book at ', nil],
      ['https://cal.example.edu/scua', 'https://cal.example.edu/scua'],
      [', or email ', nil],
      ['archives@example.edu', 'mailto:archives@example.edu'],
      ['.', nil]
    ], pairs(text)
  end

  def test_plain_text_is_one_segment
    assert_equal [['Open Monday to Friday.', nil]], pairs('Open Monday to Friday.')
    assert_equal [], pairs(nil)
  end

  def test_unsafe_link_targets_stay_text
    segs = LinkedText.segments('[click](javascript:alert(1))')
    assert segs.none?(&:link?)
    assert_equal '[click](javascript:alert(1))', segs.map(&:text).join
    assert_equal [['[local](/hours)', nil]], pairs('[local](/hours)')
  end

  def test_html_in_the_text_is_never_a_link
    segs = LinkedText.segments('<script>x</script> [a](https://ok.example.edu)')
    assert_equal '<script>x</script> ', segs.first.text
    refute segs.first.link?
    assert_equal 'https://ok.example.edu', segs.last.href
  end
end
