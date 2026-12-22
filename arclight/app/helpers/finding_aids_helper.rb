# frozen_string_literal: true

module FindingAidsHelper
  # Blacklight helper_method for the "Before you visit" field: the repository's
  # visit_note with its web addresses and email addresses as links. The text is
  # escaped; only the links LinkedText recognizes become HTML.
  def link_visit_note(value:, **)
    safe_join(Array(value).map { |text| linked_text(text) }, tag.br)
  end

  def linked_text(text)
    safe_join(LinkedText.segments(text).map do |segment|
      segment.link? ? link_to(segment.text, segment.href) : segment.text
    end)
  end
end
