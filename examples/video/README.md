# Synthetic workflow example

Run these commands from the repository root after setup. The example renders original HTML, CSS and text and uses a fictional brand.

```sh
tools/video/studio create --project workflow-demo --brief examples/video/brief.md \
  --template enterprise-explainer --author demo-producer --duration 12
cp examples/video/creative.json examples/video/timeline.json .sparkles-studio/projects/workflow-demo/
tools/video/studio preview --project workflow-demo
tools/video/studio review --project workflow-demo
tools/video/studio render --project workflow-demo --candidate
```

The candidate stays under the ignored workspace. For delivery, complete the independent checks in the [workflow](../../docs/video-studio/workflow.md).
