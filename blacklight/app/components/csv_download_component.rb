# frozen_string_literal: true

# "Download CSV" beside sort, per-page and Map above search results: the same search as
# /catalog.csv (SearchResultsCsv), up to CatalogController::CSV_MAX_ROWS records.
class CsvDownloadComponent < Blacklight::Component
  def initialize(action: nil, document: nil, options: {}, url_opts: {}, link_classes: nil, **)
    super()
  end

  def call
    params = helpers.search_state.params_for_search.except(:controller, :action, :page, :per_page, :view)
    link_to helpers.search_catalog_path(params.merge(format: :csv)),
            class: 'btn btn-outline-secondary btn-sm d-inline-flex align-items-center gap-1',
            download: 'search-results.csv', rel: 'nofollow' do
      safe_join([icon, helpers.t('preservica.data.csv_link')])
    end
  end

  private

  def icon
    tag.svg(width: 16, height: 16, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': 2,
            'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': true) do
      tag.path(d: 'M12 3v12m0 0-4-4m4 4 4-4') + tag.path(d: 'M4 17v3h16v-3')
    end
  end
end
