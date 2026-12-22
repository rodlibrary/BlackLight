"""Build the starter notebook's sample dataset with python -m corpus's own packager, from INVENTED
texts, so the notebook runs offline and in CI. From the repository root:

    python notebooks/make_sample_dataset.py /tmp/sample && cp /tmp/sample/*.zip notebooks/sample-dataset.zip
"""
import io
import sys
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, ".")
from corpus import package  # noqa: E402
from corpus.preservica import PreservicaSource  # noqa: E402

NOC = "http://rightsstatements.org/vocab/NoC-US/1.0/"
ISSUES = [
    ("1898", "The ice harvest on the Cedar River drew half the school to the banks on Saturday. Professor Hale "
             "lectured the botany class on the willows of Black Hawk County, and the literary society debated "
             "whether Iowa should build a second normal school in Des Moines."),
    ("1901", "A new gymnasium was promised by the board of trustees. The orchestra played in Waterloo, and Miss "
             "Grace Whitford read an essay on Longfellow. The football eleven lost to Cornell College in the rain."),
    ("1904", "Students walked to Cedar Falls to hear the senator speak on the railroads. The library received two "
             "hundred volumes. The orchestra and the glee club gave a concert for the new gymnasium fund."),
    ("1907", "The literary society debated woman suffrage before a full chapel. Professor Hale returned from "
             "Chicago with specimens for the museum, and the class of 1907 planted an elm by the library."),
    ("1910", "Floods on the Cedar River closed the bridge to Waterloo for a week. The football eleven beat "
             "Penn College. Miss Whitford, now a teacher in Dubuque, wrote to the editors about rural schools."),
    ("1913", "The new library opened its doors in January. The glee club travelled to Des Moines, and the "
             "literary society celebrated its twentieth year with a banquet and a reading of the old minutes."),
]


def alto(text, conf):
    words = "".join(f'<String CONTENT="{w}" WC="{conf}"/><SP/>' for w in text.split())
    return (f'<alto xmlns="http://www.loc.gov/standards/alto/ns-v4#"><Layout><Page><PrintSpace><TextBlock>'
            f'<TextLine>{words}</TextLine></TextBlock></PrintSpace></Page></Layout></alto>').encode()


class SampleAPI:
    def __init__(self):
        self.folder_ = NS(reference="sample", title="Sample student magazine (invented)", security_tag="open",
                          entity_type=NS(value="FOLDER"),
                          description="INVENTED sample texts for trying the starter notebook. Not real collection content.")

    def folder(self, ref):
        return self.folder_

    def descendants(self, ref):
        for i, _ in enumerate(ISSUES):
            yield self.asset(f"s{i + 1}")

    def asset(self, ref):
        i = int(ref[1:]) - 1
        return NS(reference=ref, title=f"Sample magazine, {ISSUES[i][0]} issue", security_tag="open",
                  entity_type=NS(value="ASSET"), description="", parent="sample")

    def metadata_for_entity(self, asset, schema):
        if "mods" not in schema:
            return None
        year = ISSUES[int(asset.reference[1:]) - 1][0]
        return (f'<mods xmlns="http://www.loc.gov/mods/v3" xmlns:xlink="http://www.w3.org/1999/xlink">'
                f'<titleInfo><title>{asset.title}</title></titleInfo><originInfo><dateIssued>{year}</dateIssued>'
                f'</originInfo><identifier type="local">SAMPLE-{asset.reference}</identifier>'
                f'<subject><topic>Student life</topic></subject>'
                f'<accessCondition type="use and reproduction" xlink:href="{NOC}"/></mods>')

    def representations(self, asset):
        return [NS(rep_type=NS(value="Access"), asset=asset.reference)]

    def content_objects(self, rep):
        return [NS(reference=rep.asset + "-1", asset=rep.asset)]

    def generations(self, co):
        i = int(co.asset[1:]) - 1
        conf = [0.93, 0.88, 0.95, 0.79, 0.91, 0.97][i]
        data = alto(ISSUES[i][1], conf)
        return [NS(active=True, bitstreams=[NS(filename=f"{co.asset}.xml", length=len(data), data=data)])]

    def bitstream_bytes(self, b):
        return io.BytesIO(b.data)


out = Path(sys.argv[1])
opts = package.Options(folder="sample", out=out, version="0.1",
                       title="Sample student magazine (invented): full text and metadata",
                       text_method="INVENTED sample texts, written for the starter notebook and encoded as ALTO OCR. "
                                   "They are not from any real collection.")
result = package.build(PreservicaSource(SampleAPI()), opts)
z = package.make_zip(result.folder, "0.1")
print(package.report(result))
print(z)
