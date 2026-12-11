"""Bounded pixel comparisons of verified synthetic CI captures; requires Pillow."""
import argparse
import io
import json
import zipfile
from screenshot_bundle import inspect
from visual_comparison import verified_images
from visual_history import compare

MAX_PIXELS=16_000_000
TILE=256
MAX_REGIONS=12

def compare_png(old,new,dimensions,threshold=8):
    """Compare visible RGB on white; no resizing or automatic alignment."""
    from PIL import Image,ImageChops
    if type(threshold) is not int or not 0<=threshold<=255:raise ValueError("Threshold out of range")
    width,height=dimensions
    if width<=0 or height<=0 or width*height>MAX_PIXELS:raise ValueError("Pixel limit")
    def decode(data):
        with Image.open(io.BytesIO(data),formats=["PNG"]) as image:
            if image.size!=(width,height) or getattr(image,"n_frames",1)!=1:
                raise ValueError("Unexpected dimensions or animation")
            rgba=image.convert("RGBA")
            background=Image.new("RGBA",rgba.size,"white")
            return Image.alpha_composite(background,rgba).convert("RGB")
    a,b=decode(old),decode(new)
    r,g,blue=ImageChops.difference(a,b).split()
    maximum=ImageChops.lighter(ImageChops.lighter(r,g),blue)
    hist=maximum.histogram()
    changed=width*height-hist[0]
    significant=sum(hist[threshold+1:])
    mask=maximum.point([255 if i>threshold else 0 for i in range(256)])
    regions=[]
    if significant:
        for y in range(0,height,TILE):
            for x in range(0,width,TILE):
                box=(x,y,min(x+TILE,width),min(y+TILE,height))
                count=mask.crop(box).histogram()[255]
                if count:regions.append({"bounds":list(box),"changed_pixels":count})
    regions.sort(key=lambda r:(-r["changed_pixels"],r["bounds"][1],r["bounds"][0]))
    return {"state":"compared","dimensions":[width,height],"pixels":width*height,
            "changed_pixels":changed,"pixels_above_threshold":significant,
            "changed_fraction":changed/(width*height),
            "fraction_above_threshold":significant/(width*height),
            "mean_max_channel_difference":sum(i*n for i,n in enumerate(hist))/(width*height),
            "bounding_box_above_threshold":list(mask.getbbox()) if significant else None,
            "regions":regions[:MAX_REGIONS],"regions_truncated":len(regions)>MAX_REGIONS}

def build(old_path,new_path,older,newer,threshold=8):
    if type(threshold) is not int or not 0<=threshold<=255:raise ValueError("Threshold out of range")
    report=compare(older,newer)
    if not report["both_expected_archive_digests_matched"]:raise ValueError("Both expected archive digests required")
    old,new=verified_images(old_path,older),verified_images(new_path,newer)
    results=[]
    for row in report["captures"]:
        name=row["filename"]
        if name not in old or name not in new:result={"state":"unpaired"}
        elif row["older_dimensions"]!=row["newer_dimensions"]:result={"state":"different_dimensions"}
        elif row["older_dimensions"][0]*row["older_dimensions"][1]>MAX_PIXELS:result={"state":"pixel_limit"}
        else:result=compare_png(old[name],new[name],row["older_dimensions"],threshold)
        results.append({"filename":name,**result})
    return {"schema_version":1,"kind":"synthetic_pixel_comparison","older":report["older"],"newer":report["newer"],
            "threshold":threshold,"background":"white","channel_metric":"max_absolute_RGB_difference",
            "region_tile_pixels":TILE,"coordinates":"zero_based_left_top_right_bottom_exclusive",
            "captures":results,"compared_captures":sum(r["state"]=="compared" for r in results),
            "both_expected_archive_digests_matched":True,"fixture_equivalence_verified":False,
            "layout_change_attributed":False,"improvement_verified":False,"production_ready":False,
            "owner_mac_commissioned":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for side in ("older","newer"):
        for suffix in ("","-commit","-run","-sha256"):parser.add_argument("--"+side+suffix,required=True)
    parser.add_argument("--threshold",type=int,default=8)
    args=parser.parse_args()
    try:
        reports=[inspect(getattr(args,side),getattr(args,side+"_commit"),getattr(args,side+"_run"),getattr(args,side+"_sha256")) for side in ("older","newer")]
        print(json.dumps(build(args.older,args.newer,*reports,threshold=args.threshold),indent=2))
        return 0
    except ImportError:
        print(json.dumps({"state":"dependency_missing","dependency":"Pillow"}));return 1
    except (OSError,ValueError,KeyError,TypeError,AttributeError,zipfile.BadZipFile):
        print(json.dumps({"state":"rejected"}));return 1

if __name__=="__main__":raise SystemExit(main())
