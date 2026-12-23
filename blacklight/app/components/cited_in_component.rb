# frozen_string_literal: true

# "Cited in" on a record page: published journal articles (Janeway) that cite the record.
# An item lists its own articles. A collection lists the articles that cite the collection
# itself or any item in it, with how many of its items each one cites.
#
# The ingest stores each article in cited_in_ssim as "Title|URL" (ingest/janeway/citations.py,
# ingest/core.py), the same shape as exhibit_ssim, so ExhibitLink parses both.
class CitedInComponent < Blacklight::Component
  LIMIT = 12

  def initialize(document:)
    super()
    @document = document
  end

  def render?
    links.any?
  end

  def folder?
    @document['entity_type_ssi'] == 'folder'
  end

  def links
    @links ||= folder? ? collection_links : ExhibitLink.list(@document['cited_in_ssim'])
  end

  def heading_id
    "cited-in-#{@document.id}"
  end

  private

  def collection_links
    own = ExhibitLink.list(@document['cited_in_ssim'])
    used = ExhibitLink.from_facet(facet_counts)
    (used + own.reject { |o| used.any? { |u| u.url == o.url } }).first(LIMIT)
  rescue StandardError => e
    Rails.logger.warn("cited-in links for #{@document.id}: #{e.message}")
    ExhibitLink.list(@document['cited_in_ssim'])
  end

  # Same query as ExhibitLinksComponent: folder id in $folder so it is never parsed as query syntax.
  def facet_counts
    response = CatalogController.blacklight_config.repository.search(params: {
      q: '*:*', defType: 'lucene', rows: 0, folder: @document.id, spellcheck: false,
      fq: ['{!term f=ancestor_ids_ssim v=$folder}'],
      facet: true, 'facet.field': 'cited_in_ssim', 'facet.limit': LIMIT, 'facet.mincount': 1
    })
    response.dig('facet_counts', 'facet_fields', 'cited_in_ssim')
  end
end
