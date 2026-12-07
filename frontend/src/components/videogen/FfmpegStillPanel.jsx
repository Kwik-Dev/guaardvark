// frontend/src/components/videogen/FfmpegStillPanel.jsx
// The FFmpeg still-to-video mode: one still in, one moving clip out, on the CPU.
//
// Every pattern moves the CAMERA only — the artwork is never re-rendered, so there
// is no distortion and no colour shift, and no GPU or AI model is involved. The
// request goes to POST /api/batch-video/ffmpeg/stills (backend/api/
// batch_video_generation_api.py), which registers each clip as a Document so it
// lands in the Media library beside the AI renders.
//
// The stills themselves are picked with the prompt card's own uploader/gallery;
// this panel only owns the camera settings and the result list.

import React from "react";
import {
  Box,
  Button,
  List,
  ListItem,
  ListItemText,
  MenuItem,
  Slider,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import DownloadIcon from "@mui/icons-material/Download";
import CollapsibleAlert from "../common/CollapsibleAlert";
import { ActionButton, ChoiceChips, Hint } from "../settings/ui";
import { API_BASE } from "./videoGenPage";
import { useUiTranslation } from "../../i18n";

// The values the route accepts (backend/services/ffmpeg_still_video_generator.py)
// with their locale keys; the chips show the label and the line under them the note.
const PATTERNS = [
  { value: "static", labelKey: "videoGenerator.ffmpeg.patternStaticLabel", noteKey: "videoGenerator.ffmpeg.patternStatic" },
  { value: "ken_burns_zoom", labelKey: "videoGenerator.ffmpeg.patternZoomLabel", noteKey: "videoGenerator.ffmpeg.patternZoom" },
  { value: "ken_burns_pan", labelKey: "videoGenerator.ffmpeg.patternPanLabel", noteKey: "videoGenerator.ffmpeg.patternPan" },
];

const PAN_DIRECTIONS = [
  { value: "left-to-right", labelKey: "videoGenerator.ffmpeg.directionLeftRight" },
  { value: "right-to-left", labelKey: "videoGenerator.ffmpeg.directionRightLeft" },
  { value: "top-to-bottom", labelKey: "videoGenerator.ffmpeg.directionTopBottom" },
  { value: "bottom-to-top", labelKey: "videoGenerator.ffmpeg.directionBottomTop" },
  { value: "random", labelKey: "videoGenerator.ffmpeg.directionRandom" },
];

const FRAMING = [
  { value: "fit", labelKey: "videoGenerator.ffmpeg.framingLetterboxLabel", noteKey: "videoGenerator.ffmpeg.framingLetterbox" },
  { value: "cover", labelKey: "videoGenerator.ffmpeg.framingCoverLabel", noteKey: "videoGenerator.ffmpeg.framingCover" },
  { value: "native", labelKey: "videoGenerator.ffmpeg.framingNativeLabel", noteKey: "videoGenerator.ffmpeg.framingNative" },
];

const RESOLUTIONS = [
  { value: "854x480", label: "480p" },
  { value: "1280x720", label: "720p" },
  { value: "1920x1080", label: "1080p" },
];

const FfmpegStillPanel = ({
  config,
  setConfig,
  selectedImages = [],
  generating = false,
  disabled = false,
  error = "",
  results = null,
  canGenerate = false,
  onGenerate,
  onClearResults,
}) => {
  const { t } = useUiTranslation();
  const set = (patch) => setConfig((current) => ({ ...current, ...patch }));
  const pattern = PATTERNS.find((p) => p.value === config.pattern);
  const framing = FRAMING.find((f) => f.value === config.framing);
  const busy = generating || disabled;
  const chips = (options) => options.map((o) => ({ ...o, label: t(o.labelKey) }));

  return (
    <Stack spacing={1.5} sx={{ mt: 0.5, minHeight: 0, overflow: "auto", pr: 0.5 }}>
      <CollapsibleAlert severity="info" variant="outlined" sx={{ py: 0.25 }}>
        {t("videoGenerator.ffmpeg.intro")}
      </CollapsibleAlert>

      <Box>
        <Typography variant="caption" sx={{ fontWeight: "bold", color: "text.secondary" }}>
          {t("videoGenerator.ffmpeg.pattern")}
        </Typography>
        <Box sx={{ mt: 0.5 }}>
          <ChoiceChips
            ariaLabel={t("videoGenerator.ffmpeg.pattern")}
            value={config.pattern}
            onChange={(v) => set({ pattern: v })}
            options={chips(PATTERNS)}
            disabled={busy}
          />
        </Box>
        <Hint>{pattern?.noteKey ? t(pattern.noteKey) : ""}</Hint>
      </Box>

      {config.pattern === "ken_burns_pan" && (
        <Box>
          <Typography variant="caption" sx={{ fontWeight: "bold", color: "text.secondary" }}>
            {t("videoGenerator.ffmpeg.panDirection")}
          </Typography>
          <Box sx={{ mt: 0.5 }}>
            <ChoiceChips
              ariaLabel={t("videoGenerator.ffmpeg.panDirection")}
              value={config.pan_direction}
              onChange={(v) => set({ pan_direction: v })}
                options={chips(PAN_DIRECTIONS)}
              disabled={busy}
            />
          </Box>
        </Box>
      )}

      <Box>
        <Typography variant="caption" sx={{ fontWeight: "bold", color: "text.secondary" }}>
          {t("videoGenerator.ffmpeg.framing")}
        </Typography>
        <Box sx={{ mt: 0.5 }}>
          <ChoiceChips
            ariaLabel={t("videoGenerator.ffmpeg.framing")}
            value={config.framing}
            onChange={(v) => set({ framing: v })}
            options={chips(FRAMING)}
            disabled={busy}
          />
        </Box>
        <Hint>{framing?.noteKey ? t(framing.noteKey) : ""}</Hint>
        {config.framing === "native" && (
          <Stack direction="row" spacing={1} sx={{ mt: 0.5, alignItems: "center" }}>
            <TextField
              size="small"
              label={t("videoGenerator.ffmpeg.minSize")}
              placeholder={t("videoGenerator.ffmpeg.minSizePlaceholder")}
              value={config.min_size}
              onChange={(e) => set({ min_size: e.target.value })}
              disabled={busy}
              sx={{ width: 180 }}
            />
            <Hint>{t("videoGenerator.ffmpeg.maxIsResolution")}</Hint>
          </Stack>
        )}
      </Box>

      <Box>
        <Typography variant="caption" sx={{ fontWeight: "bold", color: "text.secondary" }}>
          {t("videoGenerator.ffmpeg.duration", { seconds: config.duration_s })}
        </Typography>
        <Slider
          value={config.duration_s}
          min={2}
          max={10}
          step={1}
          onChange={(e, v) => set({ duration_s: v })}
          valueLabelDisplay="auto"
          disabled={busy}
        />
      </Box>

      <Stack direction="row" spacing={1.5}>
        <TextField
          select
          size="small"
          label={t("videoGenerator.ffmpeg.fps")}
          value={config.fps}
          onChange={(e) => set({ fps: Number(e.target.value) })}
          disabled={busy}
          fullWidth
        >
          {[24, 25, 30].map((fps) => (
            <MenuItem key={fps} value={fps}>{fps}</MenuItem>
          ))}
        </TextField>
        <TextField
          select
          size="small"
          label={t("videoGenerator.ffmpeg.resolution")}
          value={`${config.width}x${config.height}`}
          onChange={(e) => {
            const [width, height] = e.target.value.split("x").map(Number);
            set({ width, height });
          }}
          disabled={busy}
          fullWidth
        >
          {RESOLUTIONS.map((r) => (
            <MenuItem key={r.value} value={r.value}>{r.label}</MenuItem>
          ))}
        </TextField>
      </Stack>

      {/* Focus point: what the camera keeps centered while it moves. */}
      {config.pattern !== "static" && (
        <Box>
          <Stack direction="row" sx={{ justifyContent: "space-between", alignItems: "center" }}>
            <Typography variant="caption" sx={{ fontWeight: "bold", color: "text.secondary" }}>
              {t("videoGenerator.ffmpeg.focusPoint")}
            </Typography>
            <Typography variant="caption" sx={{ color: "text.secondary" }}>
              X {Math.round(config.focus_x * 100)}% · Y {Math.round(config.focus_y * 100)}%
            </Typography>
          </Stack>
          {[["focus_x", "X"], ["focus_y", "Y"]].map(([key, axis]) => (
            <Stack key={key} direction="row" spacing={1} sx={{ alignItems: "center" }}>
              <Typography variant="caption" sx={{ color: "text.secondary" }}>{axis}</Typography>
              <Slider
                value={config[key]}
                min={0}
                max={1}
                step={0.05}
                size="small"
                onChange={(e, v) => set({ [key]: Number(v) })}
                disabled={busy}
                aria-label={`${t("videoGenerator.ffmpeg.focusPoint")} ${axis}`}
              />
            </Stack>
          ))}
          <Hint>
            {t("videoGenerator.ffmpeg.focusHint", )}
          </Hint>
        </Box>
      )}

      <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
        <ActionButton
          kind={canGenerate ? "primary" : "neutral"}
          onClick={onGenerate}
          loading={generating}
          disabled={!canGenerate || busy}
          sx={{ height: 36 }}
        >
          {t("videoGenerator.ffmpeg.generate")}
        </ActionButton>
        <Hint>
          {selectedImages.length === 0
            ? t("videoGenerator.ffmpeg.needStills")
            : t("videoGenerator.ffmpeg.oneClipEach")}
        </Hint>
      </Stack>

      {error && <CollapsibleAlert severity="error" variant="outlined">{error}</CollapsibleAlert>}

      {results && (
        <Box>
          <Stack direction="row" sx={{ justifyContent: "space-between", alignItems: "center", mb: 0.5 }}>
            <Typography variant="subtitle2">
              {t("videoGenerator.ffmpeg.generated", { count: results.created })}
              {results.failed > 0
                ? ` (${t("videoGenerator.ffmpeg.failed", { count: results.failed })})`
                : ""}
            </Typography>
            <Button size="small" color="inherit" onClick={onClearResults}>
              {t("videoGenerator.ffmpeg.clear")}
            </Button>
          </Stack>
          <List dense disablePadding>
            {(results.results || []).map((r, i) => (
              <ListItem key={i} divider sx={{ px: 0 }}>
                <ListItemText
                  primary={r.filename || String(r.source || "").split("/").pop()}
                  secondary={r.success
                    ? t("videoGenerator.ffmpeg.ready")
                    : r.error}
                />
                {r.success && r.document_id && (
                  <Button
                    size="small"
                    component="a"
                    href={`${API_BASE}/files/document/${r.document_id}/download`}
                    target="_blank"
                    rel="noreferrer"
                    startIcon={<DownloadIcon />}
                  >
                    {t("videoGenerator.ffmpeg.download")}
                  </Button>
                )}
              </ListItem>
            ))}
          </List>
        </Box>
      )}
    </Stack>
  );
};

export default FfmpegStillPanel;
