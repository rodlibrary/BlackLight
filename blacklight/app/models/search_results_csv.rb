# frozen_string_literal: true

require 'csv'

# Search results as CSV (/catalog.csv?q=...), one row per record, for
# spreadsheets, OpenRefine, pandas and the like. Plain Ruby (given Solr
# documents as hashes), so it can be unit tested outside Rails.
#
# Multiple values in a cell are joined with " | ". Cells that a spreadsheet
# would run as a formula (starting with =, +, -, @, tab or carriage return) get
# a leading apostrophe, so opening the file never runs anything.
class SearchResultsCsv
  SEPARATOR = ' | '

  # [column header, Solr field, or a lambda taking (document, record_url)]
  COLUMNS = [
    ['id', 'id'],
    ['url', ->(doc, url) { url }],
    ['title', 'title_tesim'],
    ['creator', 'creator_ssim'],
    ['contributor', 'contributor_ssim'],
    ['publisher', 'publisher_ssim'],
    ['date', 'date_display_ssm'],
    ['year', 'year_isim'],
    ['type', 'resource_type_ssim'],
    ['genre', 'genre_ssim'],
    ['kind', 'entity_type_ssim'],
    ['subject', 'subject_ssim'],
    ['place', 'place_ssim'],
    ['language', 'language_ssim'],
    ['collection', 'collection_ssim'],
    ['part_of', 'ancestor_titles_ssm'],
    ['description', 'abstract_tesim'],
    ['identifier', 'identifier_ssim'],
    ['doi', 'doi_ssi'],
    ['rights_statement_uri', 'rights_uri_ssi'],
    ['rights_statement', ->(doc, _url) { doc['rights_uri_ssi'] && RightsStatement.label_or_uri(doc['rights_uri_ssi']) }],
    ['rights_note', 'rights_note_ssm'],
    ['coordinates', 'coordinates_ssm'],
    ['iiif_manifest', 'iiif_manifest_ssi'],
    ['media_url', 'media_url_ssi'],
    ['full_text_url', 'full_text_url_ssi'],
    ['source', 'source_ssim']
  ].freeze

  # The Solr fields to request (fl), so large stored fields aren't fetched.
  FIELDS = (COLUMNS.map(&:last).grep(String) + %w[rights_uri_ssi]).uniq.freeze

  FORMULA_START = /\A[=+\-@\t\r]/

  # documents: Solr documents (hashes with string keys).
  # record_url: lambda from a document id to its record page URL.
  def self.generate(documents, record_url:)
    CSV.generate(headers: COLUMNS.map(&:first), write_headers: true) do |csv|
      documents.each { |doc| csv << row(doc, record_url.call(doc['id'])) }
    end
  end

  def self.row(doc, url)
    COLUMNS.map do |_header, source|
      value = source.is_a?(Proc) ? source.call(doc, url) : doc[source]
      safe(Array(value).compact.map(&:to_s).join(SEPARATOR))
    end
  end

  def self.safe(text) = text.match?(FORMULA_START) ? "'#{text}" : text
end
