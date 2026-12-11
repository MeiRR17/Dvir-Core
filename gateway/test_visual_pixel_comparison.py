import io
import unittest
from PIL import Image
from visual_pixel_comparison import compare_png

def png(image):
    output=io.BytesIO()
    image.save(output,format="PNG")
    return output.getvalue()

class VisualPixelTests(unittest.TestCase):
    def test_exact_threshold_and_bounds(self):
        before=Image.new("RGB",(300,4),"white")
        after=before.copy()
        after.putpixel((0,0),(254,255,255))
        after.putpixel((258,2),(0,255,255))
        result=compare_png(png(before),png(after),(300,4),8)
        self.assertEqual(result["changed_pixels"],2)
        self.assertEqual(result["pixels_above_threshold"],1)
        self.assertEqual(result["bounding_box_above_threshold"],[258,2,259,3])
        self.assertEqual(result["regions"],[{"bounds":[256,0,300,4],"changed_pixels":1}])
        self.assertAlmostEqual(result["changed_fraction"],2/1200)
        self.assertAlmostEqual(result["mean_max_channel_difference"],256/1200)

    def test_white_compositing_and_identical_pixels(self):
        before=png(Image.new("RGBA",(2,2),(10,20,30,0)))
        after=png(Image.new("RGBA",(2,2),(240,50,70,0)))
        result=compare_png(before,after,(2,2))
        self.assertEqual(result["changed_pixels"],0)
        self.assertIsNone(result["bounding_box_above_threshold"])
        self.assertEqual(result["regions"],[])

    def test_reject_invalid_dimensions_threshold_and_format(self):
        data=png(Image.new("RGB",(2,2)))
        for dimensions,threshold in [((3,2),8),((5000,5000),8),((2,2),-1),((2,2),256),((2,2),True)]:
            with self.assertRaises(ValueError):compare_png(data,data,dimensions,threshold)
        with self.assertRaises(OSError):compare_png(b"invalid",data,(2,2))

if __name__=="__main__":unittest.main()
