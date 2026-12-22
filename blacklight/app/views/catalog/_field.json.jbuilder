# frozen_string_literal: true

# One field in JSON results (/catalog.json, /catalog/<id>.json), overriding Blacklight's partial.
# Blacklight sends what the page shows, so a field drawn by a helper (a link, a summary, formatted
# text) would arrive as HTML. Researchers get the stored values instead: plain strings and numbers,
# always as a list.
json.set!(field_name) do
  json.id "#{document_url}##{field_name}"
  json.type 'document_value'
  json.attributes do
    json.value Array.wrap(field_presenter.values)
    json.label field_presenter.label(view_type)
  end
end
