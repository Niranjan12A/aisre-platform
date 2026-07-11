{{/*
Common labels applied to every resource in this chart.
*/}}
{{- define "aisre-platform.labels" -}}
app.kubernetes.io/part-of: aisre-platform
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version | replace "+" "_" }}
{{- end }}

{{/*
Resolves the full image reference for a given component, respecting
an optional shared registry prefix from values.yaml.
*/}}
{{- define "aisre-platform.image" -}}
{{- $registry := .Values.image.registry -}}
{{- if $registry -}}
{{ printf "%s/%s:%s" $registry .name .Values.image.tag }}
{{- else -}}
{{ printf "aisre-platform/%s:%s" .name .Values.image.tag }}
{{- end -}}
{{- end }}
