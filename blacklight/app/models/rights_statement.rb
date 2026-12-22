# frozen_string_literal: true

# Human-readable names for the machine-readable rights URIs the ingest stores in
# rights_uri_ssi: the 12 RightsStatements.org statements and the Creative
# Commons licenses and public domain tools. Used on record pages, in the Reuse
# rights filter, and in JSON and CSV results (beside the URI itself).
# Plain Ruby, so it can be unit tested outside Rails.
module RightsStatement
  RIGHTS_STATEMENTS = {
    'InC' => 'In Copyright',
    'InC-OW-EU' => 'In Copyright - EU Orphan Work',
    'InC-EDU' => 'In Copyright - Educational Use Permitted',
    'InC-NC' => 'In Copyright - Non-Commercial Use Permitted',
    'InC-RUU' => 'In Copyright - Rights-holder(s) Unlocatable or Unidentifiable',
    'NoC-CR' => 'No Copyright - Contractual Restrictions',
    'NoC-NC' => 'No Copyright - Non-Commercial Use Only',
    'NoC-OKLR' => 'No Copyright - Other Known Legal Restrictions',
    'NoC-US' => 'No Copyright - United States',
    'CNE' => 'Copyright Not Evaluated',
    'UND' => 'Copyright Undetermined',
    'NKC' => 'No Known Copyright'
  }.freeze

  CC_LICENSES = {
    'by' => 'Attribution',
    'by-sa' => 'Attribution-ShareAlike',
    'by-nd' => 'Attribution-NoDerivatives',
    'by-nc' => 'Attribution-NonCommercial',
    'by-nc-sa' => 'Attribution-NonCommercial-ShareAlike',
    'by-nc-nd' => 'Attribution-NonCommercial-NoDerivatives'
  }.freeze

  RS_PATTERN = %r{\Ahttps?://(?:www\.)?rightsstatements\.org/(?:vocab|page)/([A-Za-z-]+)/([\d.]+)/?}i
  CC_PATTERN = %r{\Ahttps?://(?:www\.)?creativecommons\.org/licenses/([a-z-]+)/([\d.]+)/?}i
  CC_PD_PATTERN = %r{\Ahttps?://(?:www\.)?creativecommons\.org/publicdomain/(zero|mark)/([\d.]+)/?}i

  module_function

  # "In Copyright - Educational Use Permitted", "Creative Commons Attribution 4.0 (CC BY 4.0)",
  # or nil for a URI this module doesn't recognize.
  def label(uri)
    uri = uri.to_s.strip
    if (m = RS_PATTERN.match(uri))
      code = RIGHTS_STATEMENTS.keys.find { |k| k.casecmp?(m[1]) }
      code && RIGHTS_STATEMENTS[code]
    elsif (m = CC_PATTERN.match(uri))
      name = CC_LICENSES[m[1].downcase]
      name && "Creative Commons #{name} #{m[2]} (CC #{m[1].upcase} #{m[2]})"
    elsif (m = CC_PD_PATTERN.match(uri))
      m[1].casecmp?('zero') ? "CC0 #{m[2]} Universal (Public Domain Dedication)" : "Public Domain Mark #{m[2]}"
    end
  end

  # The label, or the URI itself when the URI isn't one this module knows.
  def label_or_uri(uri) = label(uri) || uri.to_s
end
