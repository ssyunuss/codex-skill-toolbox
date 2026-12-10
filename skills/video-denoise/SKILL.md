---
name: video-denoise
description: "Reduce visible grain in an existing SDR video with FFmpeg."
---

# Video denoise

Choose hqdn3d or nlmeans. Omit height to keep the source dimensions. Compare denoised.mov with the source at full resolution, especially around moving edges. Read the timing and audio checks in the result.

Save a job file beside its inputs. This is the expected shape of the job.

### Job

~~~json
{
  "video": "input.mov",
  "method": "hqdn3d",
  "height": 1080
}
~~~

From the toolbox directory, run the recipe with a new output directory.

~~~sh
python workflows/run.py video-denoise --input job.json --output result
~~~

[Workflow dependencies and examples](../../workflows/README.md)
