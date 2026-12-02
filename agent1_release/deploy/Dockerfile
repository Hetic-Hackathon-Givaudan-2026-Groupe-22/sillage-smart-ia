FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 SILLAGE_ENV=production
WORKDIR /app
COPY agent1_release/requirements.txt /tmp/agent1-requirements.txt
RUN pip install --no-cache-dir -r /tmp/agent1-requirements.txt
# Only the API source, original inference code and frozen M3 weights.
# TEST23 labels, raw GT150 and M2 joblib never enter this Docker image.
COPY agent1_release /app/agent1_release
COPY agent_v1 /app/agent_v1
COPY M2/SILLAGE_M2_V4/run_m2_v4.py /app/M2/SILLAGE_M2_V4/run_m2_v4.py
COPY M2/SILLAGE_M2_V4/src /app/M2/SILLAGE_M2_V4/src
COPY M2/SILLAGE_M2_V4/v41/run_v41.py /app/M2/SILLAGE_M2_V4/v41/run_v41.py
COPY M2/SILLAGE_M2_V4/v42/run_v42.py /app/M2/SILLAGE_M2_V4/v42/run_v42.py
COPY M2/SILLAGE_M2_V4/v42/augmentation_indetermine/run_augmentation.py /app/M2/SILLAGE_M2_V4/v42/augmentation_indetermine/run_augmentation.py
COPY M2/SILLAGE_M2_V4/v43/run_v43.py /app/M2/SILLAGE_M2_V4/v43/run_v43.py
COPY M3/entrainer_cnn1d.py /app/M3/entrainer_cnn1d.py
COPY M3/persistance_v2/src /app/M3/persistance_v2/src
COPY M3/persistance_v2/pretrained/rapport_validation_real.json /app/M3/persistance_v2/pretrained/rapport_validation_real.json
COPY M3/optimisation_v3/src /app/M3/optimisation_v3/src
COPY M3/optimisation_v3/pretrained/real_train94_oof_v3/rapport_v3.json /app/M3/optimisation_v3/pretrained/real_train94_oof_v3/rapport_v3.json
COPY M3/pretest_v31/src/consolider_agent.py /app/M3/pretest_v31/src/consolider_agent.py
COPY M3/release_final_20261202/frozen_models /app/M3/release_final_20261202/frozen_models
# API central must be reachable privately behind HTTPS/reverse proxy.
USER 10001
EXPOSE 8000
CMD ["uvicorn","agent1_release.central_api_example:app","--host","0.0.0.0","--port","8000","--workers","1"]
