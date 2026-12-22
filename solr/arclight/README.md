# ArcLight Solr configset

A copy of `solr/conf` from the library's ArcLight fork
(github.com/rodlibrary/arclight) at commit
`2e3f1fee6f33fffe6d19bc2b8cd8f477eea65ee5` (2.0.0.rc1), used for the
`arclight` core. Do not edit these files here: ArcLight's indexer and search
expect this schema.

When `ARCLIGHT_REF` in `arclight/template.rb` changes, refresh the copy from the
fork at the same commit:

    git clone https://github.com/rodlibrary/arclight /tmp/arclight
    git -C /tmp/arclight checkout <ARCLIGHT_REF>
    rm -rf solr/arclight/conf && cp -R /tmp/arclight/solr/conf solr/arclight/conf

and update the commit above.
