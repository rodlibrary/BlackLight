# frozen_string_literal: true

# Static pages, such as About (/about). They use the site's Blacklight layout,
# so the header, search box and footer match the catalog.
class PagesController < ApplicationController
  def about
    # Technology lists the source systems that have records in the index (see IndexedSources).
    @systems = IndexedSources.systems
  end

  # For Researchers (/researchers): the site's data (JSON, CSV, metadata downloads, full text,
  # IIIF), its limits and how to cite it. Limits come from the running configuration.
  def researchers
    @rules = BotProtectionRules.current
    @csv_max_rows = CatalogController::CSV_MAX_ROWS
    @example_record = example_record_id
  end

  private

  # A real record id for the examples, so they work as written.
  def example_record_id
    Blacklight.default_index.connection.get('select', params: { q: '*:*', fq: 'entity_type_ssi:asset', rows: 1, fl: 'id' })
             .dig('response', 'docs', 0, 'id')
  rescue StandardError
    nil
  end
end
