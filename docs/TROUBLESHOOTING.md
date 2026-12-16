# Troubleshooting

- If port 8765 is occupied, stop the other local instance before starting this checkout.
- If a model is unavailable, check the selected model directory, free space and the file integrity status. Turn off offline mode temporarily for a download. If a partial download cannot be resumed, inspect the Model Manager error before retrying.
- Use Diagnostics.cmd to inspect CUDA availability. Restart the inference worker by unloading a model. Reduce workload if VRAM is exhausted.
- If the UI does not start after updating, stop the service, run Update.cmd and inspect the local startup logs. Keep those logs and recordings out of public issues.
