# frozen_string_literal: true

# Rails application template for the finding-aids (ArcLight) app.
# Used by bin/setup_arclight_app.
#
# ArcLight comes from the library's fork (github.com/rodlibrary/arclight),
# pinned to one commit so every install gets the same code. The fork is an
# unchanged copy of upstream; local changes belong in arclight/ in this
# repository, not in the engine. To move to a newer ArcLight, sync the fork,
# then change ARCLIGHT_REF here and refresh solr/arclight/conf (see
# docs/arclight.md).

# 2.0.0.rc1 (Dec 2026). ArcLight 2 uses Blacklight 9, the same major version as
# the Digital Collections site, and needs Ruby 3.3+ and Rails 8.1+.
ARCLIGHT_REF = ENV.fetch('ARCLIGHT_REF', '2e3f1fee6f33fffe6d19bc2b8cd8f477eea65ee5')

gem 'blacklight', '~> 9.2'
gem 'arclight', github: 'rodlibrary/arclight', ref: ARCLIGHT_REF

after_bundle do
  # Bootstrap 5's Sass doesn't compile with Dart Sass 2 ("Undefined operation
  # red(...) > 0"), and cssbundling-rails installs the newest sass. Keep 1.x
  # until Bootstrap supports Sass 2.
  run 'yarn add sass@^1'

  # No logins, like the Digital Collections site (upstream's template adds
  # Devise). Set BLACKLIGHT_INSTALL_OPTIONS to add authentication later.
  generate 'blacklight:install', ENV.fetch('BLACKLIGHT_INSTALL_OPTIONS', '')

  # With CI set, ArcLight's installer takes its stylesheet and JavaScript
  # package from the installed gem (yarn add file:<gem>) instead of looking up
  # a matching version on npm, so the front end always matches ARCLIGHT_REF.
  ENV['CI'] ||= '1'
  generate 'arclight:install', '-f'

  rake 'db:migrate'
end
