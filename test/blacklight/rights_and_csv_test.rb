# frozen_string_literal: true

# Unit tests for RightsStatement labels and SearchResultsCsv, outside Rails.
# Run: ruby test/blacklight/rights_and_csv_test.rb
require 'minitest/autorun'

ROOT = File.expand_path('../..', __dir__)
require File.join(ROOT, 'blacklight/app/models/rights_statement')
require File.join(ROOT, 'blacklight/app/models/search_results_csv')

class RightsStatementTest < Minitest::Test
  def test_rightsstatements_org
    assert_equal 'In Copyright - Educational Use Permitted',
                 RightsStatement.label('http://rightsstatements.org/vocab/InC-EDU/1.0/')
    assert_equal 'No Copyright - United States', RightsStatement.label('https://rightsstatements.org/page/NoC-US/1.0/?language=en')
    assert_equal 'Copyright Not Evaluated', RightsStatement.label('http://rightsstatements.org/vocab/cne/1.0')
    assert_nil RightsStatement.label('http://rightsstatements.org/vocab/BOGUS/1.0/')
  end

  def test_creative_commons
    assert_equal 'Creative Commons Attribution 4.0 (CC BY 4.0)',
                 RightsStatement.label('https://creativecommons.org/licenses/by/4.0/')
    assert_equal 'Creative Commons Attribution-NonCommercial-ShareAlike 3.0 (CC BY-NC-SA 3.0)',
                 RightsStatement.label('http://creativecommons.org/licenses/by-nc-sa/3.0/')
    assert_equal 'CC0 1.0 Universal (Public Domain Dedication)',
                 RightsStatement.label('https://creativecommons.org/publicdomain/zero/1.0/')
    assert_equal 'Public Domain Mark 1.0', RightsStatement.label('https://creativecommons.org/publicdomain/mark/1.0/')
  end

  def test_unknown_falls_back_to_the_uri
    assert_nil RightsStatement.label('https://example.edu/rights')
    assert_equal 'https://example.edu/rights', RightsStatement.label_or_uri('https://example.edu/rights')
  end
end

class SearchResultsCsvTest < Minitest::Test
  DOC = {
    'id' => 'preservica-1', 'title_tesim' => ['Flood minutes'], 'creator_ssim' => ['Carrow, Elinor', 'Harlan, M.'],
    'year_isim' => [1952], 'rights_uri_ssi' => 'http://rightsstatements.org/vocab/NoC-US/1.0/',
    'full_text_url_ssi' => 'https://media.example.edu/x.txt', 'abstract_tesim' => ['=HYPERLINK("http://evil")']
  }.freeze

  def rows
    csv = SearchResultsCsv.generate([DOC], record_url: ->(id) { "https://dc.example.edu/catalog/#{id}" })
    CSV.parse(csv, headers: true)
  end

  def test_header_and_values
    row = rows.first
    assert_equal SearchResultsCsv::COLUMNS.map(&:first), rows.headers
    assert_equal 'https://dc.example.edu/catalog/preservica-1', row['url']
    assert_equal 'Carrow, Elinor | Harlan, M.', row['creator']
    assert_equal '1952', row['year']
    assert_equal 'No Copyright - United States', row['rights_statement']
    assert_equal 'http://rightsstatements.org/vocab/NoC-US/1.0/', row['rights_statement_uri']
    assert_equal 'https://media.example.edu/x.txt', row['full_text_url']
    assert_equal '', row['doi']
  end

  def test_formula_cells_are_neutralised
    assert_equal %('=HYPERLINK("http://evil")), rows.first['description']
    assert_equal "'-5", SearchResultsCsv.safe('-5')
    assert_equal 'Plain', SearchResultsCsv.safe('Plain')
  end

  def test_fields_cover_every_solr_column
    assert_includes SearchResultsCsv::FIELDS, 'full_text_url_ssi'
    refute_includes SearchResultsCsv::FIELDS, 'mods_xml_ss'
  end
end
