# frozen_string_literal: true

# "Digital exhibits" on a record page: the Omeka S exhibits that feature it.
# An item lists its own exhibits. A collection lists the exhibits that use the
# collection itself or any item in it, with how many of its items each one uses.
class ExhibitLinksComponent < Blacklight::Component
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
    @links ||= folder? ? collection_links : ExhibitLink.list(@document['exhibit_ssim'])
  end

  def heading_id
    "exhibits-#{@document.id}"
  end

  private

  def collection_links
    own = ExhibitLink.list(@document['exhibit_ssim'])
    used = ExhibitLink.from_facet(facet_counts)
    (used + own.reject { |o| used.any? { |u| u.url == o.url } }).first(LIMIT)
  rescue StandardError => e
    Rails.logger.warn("exhibit links for #{@document.id}: #{e.message}")
    ExhibitLink.list(@document['exhibit_ssim'])
  end

  # Folder id in a separate parameter ($folder) so it is never parsed as query syntax.
  # CatalogController's repository rather than helpers': render? runs before this component has a
  # view context (PreservicaDocumentComponent asks first), when helpers raise.
  def facet_counts
    response = CatalogController.blacklight_config.repository.search(params: {
      q: '*:*', defType: 'lucene', rows: 0, folder: @document.id, spellcheck: false,
      fq: ['{!term f=ancestor_ids_ssim v=$folder}'],
      facet: true, 'facet.field': 'exhibit_ssim', 'facet.limit': LIMIT, 'facet.mincount': 1
    })
    response.dig('facet_counts', 'facet_fields', 'exhibit_ssim')
  end
end
