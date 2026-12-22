# frozen_string_literal: true

# /sitemap.xml (an index) and /sitemap/:page.xml (up to PAGE_SIZE record pages
# each), so search engines can reach every record without crawling searches.
# Reads ids straight from Solr. Set config.x.sitemap_fq in an initializer to
# limit which documents are listed (the finding-aids app lists collections only).
class SitemapsController < ActionController::Base
  PAGE_SIZE = 10_000

  def index
    expires_in 1.hour, public: true
    pages = (solr_select(rows: 0)['response']['numFound'].to_i / PAGE_SIZE.to_f).ceil
    urls = (0...[pages, 1].max).map { |page| sitemap_page_url(page, format: :xml) }
    render xml: SitemapXml.index(urls)
  end

  def show
    expires_in 1.hour, public: true
    page = params[:page].to_i
    docs = solr_select(rows: PAGE_SIZE, start: page * PAGE_SIZE, fl: 'id,timestamp', sort: 'id asc')['response']['docs']
    return head(:not_found) if docs.empty? && page.positive?

    render xml: SitemapXml.urlset(docs.map { |doc| [solr_document_url(doc['id']), doc['timestamp']] })
  end

  private

  def solr_select(**params)
    query = { q: '*:*', wt: 'json', defType: 'lucene' }.merge(params)
    query[:fq] = Rails.configuration.x.sitemap_fq if Rails.configuration.x.sitemap_fq.present?
    Blacklight.default_index.connection.get('select', params: query)
  end
end
