# frozen_string_literal: true

# The finding-aids sitemap lists each finding aid's collection page, not every
# component: search engines reach the components from there.
Rails.application.config.x.sitemap_fq = 'component_level_isim:0'
