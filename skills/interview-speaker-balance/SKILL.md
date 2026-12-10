---
name: interview-speaker-balance
description: "Balance quiet and loud interview voices while retaining the music intro."
---

# Interview speaker balance

Pass a local mono or stereo WAV directly with --input for alternating speech. The offline Silero detector marks speech intervals. Each interval is measured again in the rendered interview.wav. Detected phrases carry sequence numbers. Use a JSON job for confirmed speaker labels or isolated recordings. For known nonoverlapping turns provide turns with speaker, start and end in seconds. For aligned recordings provide stems with speaker, audio and optional channel (zero based), plus an optional separate music bed. Overlapping voices and music under speech require isolated tracks for independent level changes. Set overlap to true for a mixed recording known to contain competing voices. The integrated setting controls speech LUFS and truePeak the final ceiling. Read interview.json and listen to the music, edits and voices in interview.wav.

Save a job file beside its inputs. This is the expected shape of the job.

### Job

~~~json
{
  "audio": "interview.wav"
}
~~~

From the toolbox directory, run the recipe with a new output directory.

~~~sh
python workflows/run.py interview-speaker-balance --input job.json --output result
~~~

[Workflow dependencies and examples](../../workflows/README.md)
