# frozen_string_literal: true

# Blacklight configuration for the Preservica discovery site.
#
# Field names follow the documents written by the ingest pipeline
# (ingest/core.py, docs/solr-fields.md). Keep the two in step.
class CatalogController < ApplicationController
  include Blacklight::Catalog
  helper_method :data_request?

  # Weighted fields for the "All fields" search. Set explicitly so Blacklight
  # doesn't depend on the Solr handler defaults.
  ALL_FIELDS_QF = %w[
    title_tesim^20 alternative_title_tesim^10 creator_tesim^8 contributor_tesim^4 subject_tesim^5
    collection_ssim^3 place_ssim^3 abstract_tesim^2 note_tesim full_text_teim identifier_ssim id
  ].join(' ').freeze
  ALL_FIELDS_PF = 'title_tesim^30 abstract_tesim^5 full_text_teim^2'

  configure_blacklight do |config|
    config.default_solr_params = {
      rows: 10,
      defType: 'edismax',
      qf: ALL_FIELDS_QF,
      pf: ALL_FIELDS_PF
    }

    config.index.title_field = 'title_tesim'
    # Cached Preservica thumbnail or a public thumbnail URL (ApplicationHelper#preservica_thumbnail).
    config.index.thumbnail_method = :preservica_thumbnail
    config.show.title_field = 'title_tesim'
    # Breadcrumbs above every record and, on collection pages, the collection's contents.
    config.show.document_component = PreservicaDocumentComponent
    # Image, PDF, audio, video or IIIF preview above the record's metadata.
    config.show.document_embed_component = MediaPreviewComponent

    # --- Search results -------------------------------------------------------
    config.add_index_field 'entity_type_ssim', label: 'Kind'
    config.add_index_field 'ancestor_titles_ssm', label: 'Part of', helper_method: :render_part_of
    config.add_index_field 'creator_ssim', label: 'Creator', link_to_facet: true
    config.add_index_field 'date_display_ssm', label: 'Date'
    config.add_index_field 'resource_type_ssim', label: 'Type'
    config.add_index_field 'abstract_tesim', label: 'Summary', helper_method: :render_summary
    # JSON and CSV only (data_request?): what researchers need to cite, reuse and fetch each record.
    data_only = { if: :data_request? }
    config.add_index_field 'identifier_ssim', label: 'Identifier', **data_only
    config.add_index_field 'doi_ssi', label: 'DOI', **data_only
    config.add_index_field 'collection_ssim', label: 'Collection', **data_only
    config.add_index_field 'subject_ssim', label: 'Subjects', **data_only
    config.add_index_field 'place_ssim', label: 'Places', **data_only
    config.add_index_field 'year_isim', label: 'Year', **data_only
    config.add_index_field 'coordinates_ssm', label: 'Coordinates', **data_only
    config.add_index_field 'rights_uri_ssi', label: 'Rights statement URI', **data_only
    config.add_index_field 'rights_statement', label: 'Rights statement', **data_only,
                                               values: ->(_config, doc, _context) { rights_label_values(doc) }
    config.add_index_field 'rights_note_ssm', label: 'Rights', **data_only
    config.add_index_field 'iiif_manifest_ssi', label: 'IIIF manifest', **data_only
    config.add_index_field 'media_url_ssi', label: 'Access copy', **data_only
    config.add_index_field 'full_text_url_ssi', label: 'Full text', **data_only

    # --- Record page ----------------------------------------------------------
    config.add_show_field 'alternative_title_tesim', label: 'Other title'
    config.add_show_field 'creator_ssim', label: 'Creator', link_to_facet: true
    config.add_show_field 'contributor_ssim', label: 'Contributor', link_to_facet: true
    config.add_show_field 'publisher_ssim', label: 'Publisher', link_to_facet: true
    config.add_show_field 'date_display_ssm', label: 'Date'
    config.add_show_field 'resource_type_ssim', label: 'Type', link_to_facet: true
    config.add_show_field 'genre_ssim', label: 'Genre', link_to_facet: true
    config.add_show_field 'abstract_tesim', label: 'Description', helper_method: :render_rich_text
    config.add_show_field 'note_tesim', label: 'Notes', helper_method: :render_rich_text
    config.add_show_field 'subject_ssim', label: 'Subjects', link_to_facet: true
    config.add_show_field 'place_ssim', label: 'Places', link_to_facet: true
    config.add_show_field 'language_ssim', label: 'Language', link_to_facet: true
    config.add_show_field 'extent_ssm', label: 'Extent of original'
    config.add_show_field 'collection_ssim', label: 'Collection', link_to_facet: true
    config.add_show_field 'department_ssim', label: 'Department', link_to_facet: true
    config.add_show_field 'relation_ssm', label: 'Related'
    config.add_show_field 'physical_location_ssm', label: 'Original held at'
    config.add_show_field 'shelf_locator_ssm', label: 'Location of original'
    config.add_show_field 'rights_note_ssm', label: 'Rights'
    config.add_show_field 'rights_uri_ssi', label: 'Rights statement', helper_method: :render_rights_statement
    config.add_show_field 'rights_statement', label: 'Rights statement name', if: :data_request?,
                                              values: ->(_config, doc, _context) { rights_label_values(doc) }
    config.add_show_field 'full_text_url_ssi', label: 'Full text', helper_method: :render_full_text_link
    config.add_show_field 'file_format_ssim', label: 'File format'
    # For Mirador, Tropy, Recogito and other IIIF tools (the viewer above uses it too).
    config.add_show_field 'iiif_manifest_ssi', label: 'IIIF manifest', helper_method: :render_iiif_manifest_link
    config.add_show_field 'doi_ssi', label: 'DOI', helper_method: :render_doi_link
    # Collection pages: the collection's text dataset (python -m corpus; datasets in config.yaml).
    config.add_show_field 'dataset_ssm', label: 'Download as data', helper_method: :render_dataset_links
    config.add_show_field 'dataset_doi_ssim', label: 'Dataset DOI', helper_method: :render_doi_link
    config.add_show_field 'identifier_ssim', label: 'Identifier'
    # url_ssi (the item's Preservica page) is the "Open in Preservica" button in MediaPreviewComponent.
    # JSON only: links and context the page shows in other ways (preview, breadcrumbs, map).
    {
      'url_ssi' => 'Source page', 'media_url_ssi' => 'Access copy',
      'captions_url_ssi' => 'Captions', 'year_isim' => 'Year', 'coordinates_ssm' => 'Coordinates',
      'ancestor_titles_ssm' => 'Part of', 'collection_id_ssi' => 'Collection identifier', 'source_ssim' => 'Source'
    }.each { |field, label| config.add_show_field field, label: label, if: :data_request? }

    # --- Facets ---------------------------------------------------------------
    config.add_facet_field 'entity_type_ssim', label: 'Show', limit: 5
    # From the DCDS_local metadata fragment (local_metadata in config.yaml); only some items have it.
    config.add_facet_field 'department_ssim', label: 'Department', limit: 10
    config.add_facet_field 'collection_ssim', label: 'Collection', limit: 10
    config.add_facet_field 'resource_type_ssim', label: 'Type', limit: 10
    config.add_facet_field 'creator_ssim', label: 'Creator', limit: 10, include_in_advanced_search: false
    config.add_facet_field 'subject_ssim', label: 'Subject', limit: 10, index_range: 'A'..'Z', include_in_advanced_search: false
    config.add_facet_field 'place_ssim', label: 'Place', limit: 10, include_in_advanced_search: false
    config.add_facet_field 'genre_ssim', label: 'Genre', limit: 10
    # Plain year facet; blacklight_range_limit can replace it with a slider on the same field.
    config.add_facet_field 'year_isim', label: 'Year', limit: 15, sort: 'index', include_in_advanced_search: false
    config.add_facet_field 'language_ssim', label: 'Language', limit: 10
    config.add_facet_field 'rights_uri_ssi', label: 'Reuse rights', limit: 10, helper_method: :rights_statement_label
    config.add_facet_field 'geo', label: 'Location', include_in_advanced_search: false, query: {
      mapped: { label: 'On the map', fq: 'has_coordinates_bsi:true' }
    }
    # Not shown in the sidebar: used by breadcrumb, "browse this collection" and
    # "search within" links. The helper turns folder ids into titles in the
    # "You searched for" constraints.
    config.add_facet_field 'ancestor_ids_ssim', label: 'Within', show: false, include_in_advanced_search: false, helper_method: :folder_title
    config.add_facet_field 'parent_id_ssi', label: 'Directly in', show: false, include_in_advanced_search: false, helper_method: :folder_title
    config.add_facet_field 'level', label: 'Collections', show: false, query: {
      top: { label: 'Top-level collections', fq: 'entity_type_ssi:folder AND depth_isi:0' }
    }
    config.add_facet_fields_to_solr_request!

    # "Search this area" on the Map page sends bbox=west,south,east,north (SearchBuilder#add_map_area).
    config.search_state_fields = config.search_state_fields + [:bbox]

    # --- Search fields --------------------------------------------------------
    config.add_search_field('all_fields') do |field|
      field.label = 'All fields'
      field.solr_parameters = { qf: ALL_FIELDS_QF, pf: ALL_FIELDS_PF }
    end

    config.add_search_field('title') do |field|
      field.label = 'Title'
      field.solr_parameters = { qf: 'title_tesim^5 alternative_title_tesim', pf: 'title_tesim' }
    end

    config.add_search_field('creator') do |field|
      field.label = 'Creator'
      field.solr_parameters = { qf: 'creator_tesim contributor_tesim', pf: 'creator_tesim' }
    end

    config.add_search_field('subject') do |field|
      field.label = 'Subject'
      field.solr_parameters = { qf: 'subject_tesim place_ssim', pf: 'subject_tesim' }
    end

    config.add_search_field('full_text') do |field|
      field.label = 'Full text and transcripts'
      field.solr_parameters = { qf: 'full_text_teim', pf: 'full_text_teim' }
    end

    # --- Sorting --------------------------------------------------------------
    config.add_sort_field 'relevance', sort: 'score desc, date_sort_dtsi desc', label: 'Relevance'
    config.add_sort_field 'title', sort: 'title_ssort asc', label: 'Title A-Z'
    config.add_sort_field 'date_asc', sort: 'date_sort_dtsi asc, title_ssort asc', label: 'Oldest first'
    config.add_sort_field 'date_desc', sort: 'date_sort_dtsi desc, title_ssort asc', label: 'Newest first'
    config.add_sort_field 'creator', sort: 'creator_ssort asc, title_ssort asc', label: 'Creator A-Z'

    # --- Tools ----------------------------------------------------------------
    # No bookmarks, search history or logins: the library chose a public site without accounts.
    config.add_results_collection_tool(:sort_widget)
    config.add_results_collection_tool(:per_page_widget)
    config.add_results_collection_tool(:view_type_group)
    config.add_results_collection_tool(:map_view, component: MapLinkComponent)
    config.add_results_collection_tool(:csv_download, component: CsvDownloadComponent)

    config.add_show_tools_partial(:citation)
    # Email and SMS need a configured mailer/SMS gateway; enable them once one exists:
    # config.add_show_tools_partial(:email, callback: :email_action, validator: :email_params_valid?)

    config.add_nav_action(:about, partial: 'shared/about_nav')
    config.add_nav_action(:researchers, partial: 'shared/researchers_nav')

    # --- Advanced search (/advanced, linked beside the search bar) -----------
    # Every search field becomes a box on the form; facets become checkbox
    # lists, except the hidden ones and very long lists (creator, subject,
    # place, year) marked include_in_advanced_search: false above.
    config.advanced_search.enabled = true
    config.copy_search_field_config_to_advanced!
    config.copy_facet_field_config_to_advanced!

    config.spell_max = 5
    config.autocomplete_enabled = true
    config.autocomplete_path = 'suggest'
  end

  # Most rows a CSV download returns (CSV_MAX_ROWS); /researchers says so.
  CSV_MAX_ROWS = ENV.fetch('CSV_MAX_ROWS', '1000').to_i.clamp(1, 10_000)
  CSV_BATCH = 100

  def self.rights_label_values(doc)
    Array(doc['rights_uri_ssi']).map { |uri| RightsStatement.label_or_uri(uri) }
  end

  private

  # True for JSON and CSV requests. Fields marked `if: :data_request?` (Blacklight evaluates these on
  # the controller) appear only there, so machine-readable results carry identifiers, rights and links
  # the page doesn't show.
  def data_request?(*)
    %w[json csv].include?(params[:format].to_s)
  end

  # /catalog.csv?q=...: the search's results (not just one page), up to CSV_MAX_ROWS, fetched from
  # Solr in batches of CSV_BATCH. Counts as one search for the rate limit (BotProtection).
  def additional_response_formats(format)
    super
    format.csv do
      send_data SearchResultsCsv.generate(csv_documents, record_url: ->(id) { solr_document_url(id) }),
                type: 'text/csv; charset=utf-8', disposition: 'attachment', filename: 'search-results.csv'
    end
  end

  def csv_documents
    docs = []
    while docs.length < CSV_MAX_ROWS
      rows = [CSV_BATCH, CSV_MAX_ROWS - docs.length].min
      batch = search_service.search_results do |builder|
        builder.merge(rows: rows, start: docs.length, fl: SearchResultsCsv::FIELDS.join(','), facet: false)
      end.documents
      docs.concat(batch.map(&:to_h))
      break if batch.length < rows
    end
    docs
  end

  # A record's MODS and Dublin Core (MetadataExport) are sent as files to save, never shown in the
  # browser as pages. Registered before Blacklight's own export formats: the first handler for a format wins.
  def additional_export_formats(document, format)
    MetadataExport.available(document).each do |name|
      format.send(name) do
        send_data document.export_as(name), type: Mime[name], disposition: 'attachment',
                                            filename: MetadataExport.filename(document, name)
      end
    end
    super
  end

  # A page of search results as MODS (/catalog.mods?q=...): one <modsCollection> of the records on
  # that page that have MODS, instead of Blacklight's default of joining the records with newlines.
  # Dublin Core has no collection element, so /catalog.dc is not offered.
  def render_document_export_format(format_name)
    case format_name
    when :mods
      send_data MetadataExport.mods_collection(@response.documents), type: Mime[:mods], disposition: 'attachment',
                                                                     filename: 'search-results-mods.xml'
    when :dc then raise ActionController::UnknownFormat
    else super
    end
  end
end
