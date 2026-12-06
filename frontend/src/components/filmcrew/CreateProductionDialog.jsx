import React, { useState, useEffect, useRef } from 'react';
import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Button,
  TextField,
  Autocomplete,
  Box,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Chip,
  Stack,
  Typography
} from '@mui/material';
import UploadFileIcon from '@mui/icons-material/UploadFile';
import { getProjects } from '../../api/projectService';
import ScheduleRequestButton from '../jobs/ScheduleRequestButton';
import { useUiTranslation } from '../../i18n';
import {
  SCRIPT_TEMPLATES,
  getTemplate,
  renderTemplate,
  suggestedName,
  unfilledPlaceholders,
} from './scriptTemplates';
import { listScriptTemplates, loadScriptTemplate } from '../../api/productionService';
import CollapsibleAlert from "../common/CollapsibleAlert";

const API_BASE = '/api';

const CreateProductionDialog = ({ open, onClose, onCreated }) => {
  const { t } = useUiTranslation();
  const [name, setName] = useState('');
  const [scriptText, setScriptText] = useState('');
  const [projectId, setProjectId] = useState(null);
  const [projects, setProjects] = useState([]);
  const [templates, setTemplates] = useState([]);
  const [selectedTemplate, setSelectedTemplate] = useState(null);
  const [loading, setLoading] = useState(false);
  const [templateLoading, setTemplateLoading] = useState(false);
  const [uploadedFileName, setUploadedFileName] = useState(null);
  const [error, setError] = useState(null);
  // Installed video models that can animate a storyboard still, from the
  // registry; a model that renders its own soundtrack is flagged so the
  // choice says what it changes (scene windows with spoken lines).
  const [videoModels, setVideoModels] = useState([]);
  const [videoModel, setVideoModel] = useState('');
  const fileInputRef = useRef(null);
  // Frame shape for the storyboard stills and clips; empty sends nothing, so the backend default (16:9) applies.
  const [aspectRatio, setAspectRatio] = useState('');
  // A starting script (scriptTemplates.js). While the script is the template's
  // own text the fields write into it; a hand edit hands the script over.
  const [templateId, setTemplateId] = useState('');
  const [templateValues, setTemplateValues] = useState({});
  const [scriptEdited, setScriptEdited] = useState(false);
  const [nameEdited, setNameEdited] = useState(false);

  const template = getTemplate(templateId);
  const unfilled = template ? unfilledPlaceholders(t, templateId, scriptText) : [];

  const chooseTemplate = (id) => {
    // "Blank script" with no template chosen must not wipe a script typed by hand.
    if (id === templateId && !scriptEdited) return;
    if (!id && !templateId) return;
    setTemplateId(id);
    setTemplateValues({});
    setScriptEdited(false);
    setScriptText(id ? renderTemplate(t, id, {}) : '');
  };

  const setTemplateValue = (field, value) => {
    const next = { ...templateValues, [field]: value };
    setTemplateValues(next);
    setScriptText(renderTemplate(t, templateId, next));
    if (!nameEdited) setName(suggestedName(t, templateId, next));
  };

  const resetTemplate = () => {
    setTemplateId('');
    setTemplateValues({});
    setScriptEdited(false);
    setNameEdited(false);
  };

  useEffect(() => {
    if (open) {
      loadProjects();
      loadVideoModels();
      loadTemplates();
    }
  }, [open]);

  const loadVideoModels = async () => {
    try {
      const res = await fetch(`${API_BASE}/batch-video/models`);
      const data = res.ok ? await res.json() : null;
      const rows = (data?.data?.models || []).filter(
        (m) => m.capabilities && (m.capabilities.supports_i2v || (m.capabilities.modes || []).includes('ref2v'))
      );
      setVideoModels(rows);
    } catch (e) {
      setVideoModels([]);
    }
  };

  const loadProjects = async () => {
    const data = await getProjects();
    if (Array.isArray(data)) {
      setProjects(data);
    }
  };

  // What Create sends now and a scheduled production sends later.
  const productionPayload = () => {
    const settings = {
      ...(videoModel ? { video_model: videoModel } : {}),
      ...(aspectRatio ? { aspect_ratio: aspectRatio } : {}),
    };
    return {
      name,
      script_text: scriptText,
      project_id: projectId?.id || null,
      ...(Object.keys(settings).length ? { settings } : {})
    };
  };

  const loadTemplates = async () => {
    try {
      const data = await listScriptTemplates();
      setTemplates(data.templates || []);
    } catch (err) {
      // Non-fatal: templates are optional.
      setTemplates([]);
    }
  };

  const handleTemplateChange = async (_, newValue) => {
    setSelectedTemplate(newValue);
    setUploadedFileName(null);
    if (!newValue) {
      return;
    }
    setTemplateLoading(true);
    setError(null);
    try {
      const text = await loadScriptTemplate(newValue.filename);
      setScriptText(text);
      if (!name) {
        setName(newValue.name);
      }
    } catch (err) {
      setError(err.message || `Failed to load template ${newValue.filename}`);
    } finally {
      setTemplateLoading(false);
    }
  };

  const handleFileSelect = (event) => {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }
    const allowed = /\.(txt|fountain|md)$/i;
    if (!allowed.test(file.name)) {
      setError(`Unsupported file type: ${file.name}. Please upload .txt, .fountain, or .md files.`);
      event.target.value = '';
      return;
    }
    if (file.size > 2 * 1024 * 1024) {
      setError(`File too large: ${file.name}. Maximum size is 2MB.`);
      event.target.value = '';
      return;
    }

    const reader = new FileReader();
    reader.onload = (e) => {
      setScriptText(e.target.result || '');
      setUploadedFileName(file.name);
      setSelectedTemplate(null);
      if (!name) {
        // Strip extension for the default production name.
        setName(file.name.replace(/\.[^/.]+$/, '').replace(/[_-]+/g, ' ').trim());
      }
      setError(null);
    };
    reader.onerror = () => {
      setError(`Failed to read file: ${file.name}`);
    };
    reader.readAsText(file);
    event.target.value = '';
  };

  const handleSubmit = async () => {
    if (!name || !scriptText) {
      setError(t('filmCrew.create.required'));
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const payload = productionPayload();
      await onCreated(payload);
      onClose();
      // Reset form
      setName('');
      setScriptText('');
      setProjectId(null);
      setVideoModel('');
      setSelectedTemplate(null);
      setUploadedFileName(null);
      setAspectRatio('');
      resetTemplate();
    } catch (err) {
      setError(err.message || t('filmCrew.create.failed'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <Dialog open={open} onClose={onClose} maxWidth="md" fullWidth>
      <DialogTitle>{t('filmCrew.create.title')}</DialogTitle>
      <DialogContent>
        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2, mt: 1 }}>
          {error && <CollapsibleAlert severity="error">{error}</CollapsibleAlert>}
          <TextField
            label={t('filmCrew.create.name')}
            fullWidth
            value={name}
            onChange={(e) => {
              setName(e.target.value);
              setNameEdited(true);
            }}
            required
          />
          <Autocomplete
            options={projects}
            getOptionLabel={(option) => option.name || ''}
            renderInput={(params) => <TextField {...params} label={t('filmCrew.create.project')} />}
            value={projectId}
            onChange={(_, newValue) => setProjectId(newValue)}
          />
          {videoModels.length > 0 && (
            <FormControl fullWidth size="small">
              <InputLabel>{t('filmCrew.create.videoModel')}</InputLabel>
              <Select
                value={videoModel}
                onChange={(e) => setVideoModel(e.target.value)}
                label={t('filmCrew.create.videoModel')}
              >
                <MenuItem value="">{t('filmCrew.create.defaultVideoModel')}</MenuItem>
                {videoModels.map((m) => (
                  <MenuItem key={m.id} value={m.id} disabled={!m.is_ready}>
                    <Box>
                      <Typography variant="body2">
                        {m.name}{m.is_ready ? '' : ` ${t('filmCrew.create.notInstalled')}`}
                      </Typography>
                      <Typography variant="caption" sx={{ color: "text.secondary" }}>
                        {m.capabilities.audio_out
                          ? t('filmCrew.create.audioModelHint')
                          : t('filmCrew.create.silentModelHint')}
                        {m.license?.attribution ? ` · ${m.license.attribution}` : ''}
                      </Typography>
                    </Box>
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
          )}
          <Autocomplete
            options={templates}
            getOptionLabel={(option) => option.name || ''}
            renderInput={(params) => (
              <TextField
                {...params}
                label="Load Script Template"
                helperText="Pick a pre-committed script from docs/film-crew-scripts to pre-fill the Script Text field."
              />
            )}
            value={selectedTemplate}
            onChange={handleTemplateChange}
            disabled={templateLoading}
          />
          <Box>
            <input
              type="file"
              accept=".txt,.fountain,.md"
              hidden
              ref={fileInputRef}
              onChange={handleFileSelect}
            />
            <Stack direction="row" spacing={1} alignItems="center">
              <Button
                variant="outlined"
                size="small"
                startIcon={<UploadFileIcon />}
                onClick={() => fileInputRef.current?.click()}
                disabled={templateLoading}
              >
                Browse Script File
              </Button>
              {uploadedFileName && (
                <Typography variant="caption" color="text.secondary">
                  Loaded: {uploadedFileName}
                </Typography>
              )}
            </Stack>
            <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 0.5 }}>
              Upload a .txt, .fountain, or .md script from your computer. This replaces the Script Text field.
            </Typography>
          </Box>
          <FormControl fullWidth size="small">
            <InputLabel>{t('filmCrew.create.frame')}</InputLabel>
            <Select
              value={aspectRatio}
              onChange={(e) => setAspectRatio(e.target.value)}
              label={t('filmCrew.create.frame')}
            >
              <MenuItem value="">{t('filmCrew.create.frameWide')}</MenuItem>
              <MenuItem value="9:16">{t('filmCrew.create.frameTall')}</MenuItem>
              <MenuItem value="1:1">{t('filmCrew.create.frameSquare')}</MenuItem>
            </Select>
          </FormControl>
          <Box>
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap' }}>
              <Typography variant="body2" sx={{ color: 'text.secondary' }}>
                {t('filmCrew.templates.startFrom')}
              </Typography>
              <Chip
                label={t('filmCrew.templates.blank')}
                size="small"
                color={templateId ? 'default' : 'primary'}
                variant={templateId ? 'outlined' : 'filled'}
                onClick={() => chooseTemplate('')}
              />
              {SCRIPT_TEMPLATES.map((tpl) => (
                <Chip
                  key={tpl.id}
                  label={t(`filmCrew.templates.${tpl.id}.label`)}
                  size="small"
                  color={templateId === tpl.id ? 'primary' : 'default'}
                  variant={templateId === tpl.id ? 'filled' : 'outlined'}
                  onClick={() => chooseTemplate(tpl.id)}
                  data-testid={`script-template-${tpl.id}`}
                />
              ))}
            </Box>
            {template && (
              <>
                <Typography variant="caption" sx={{ display: 'block', color: 'text.secondary', mt: 0.75 }}>
                  {t(`filmCrew.templates.${templateId}.help`)}
                </Typography>
                {scriptEdited ? (
                  <Typography variant="caption" sx={{ display: 'block', color: 'text.secondary', mt: 0.75 }}>
                    {t('filmCrew.templates.editedHint')}
                  </Typography>
                ) : (
                  <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr' }, gap: 1.5, mt: 1.5 }}>
                    {template.fields.map((field) => (
                      <TextField
                        key={field}
                        size="small"
                        label={t(`filmCrew.templates.${templateId}.fields.${field}`)}
                        value={templateValues[field] || ''}
                        onChange={(e) => setTemplateValue(field, e.target.value)}
                      />
                    ))}
                  </Box>
                )}
              </>
            )}
          </Box>

          <TextField
            label={t('filmCrew.create.script')}
            fullWidth
            multiline
            rows={10}
            value={scriptText}
            onChange={(e) => {
              setScriptText(e.target.value);
              if (templateId) setScriptEdited(true);
            }}
            required
            placeholder={t('filmCrew.create.scriptPlaceholder')}
            // The markup tokens go in as values: they are syntax the screenwriter
            // parses, and a literal {{…}} in the string would be read as a placeholder.
            helperText={t('filmCrew.create.castingMarkup', {
              pin: '[[Name]]',
              pinKind: '[[Name:prop]]',
              inline: '{{Name:prop}}',
            })}
          />
          {unfilled.length > 0 && (
            <CollapsibleAlert severity="info" data-testid="script-template-unfilled">
              {t('filmCrew.templates.unfilled', { placeholders: unfilled.join(', ') })}
            </CollapsibleAlert>
          )}
        </Box>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={loading}>{t('filmCrew.create.cancel')}</Button>
        <ScheduleRequestButton
          disabled={loading || !name || !scriptText || unfilled.length > 0}
          tooltip={t('filmCrew.schedule.startHelp')}
          onScheduled={onClose}
          job={() => ({
            type: 'film_crew',
            variant: 'start',
            name: t('filmCrew.schedule.startName', { name }),
            request: productionPayload(),
          })}
        />
        <Button 
          onClick={handleSubmit} 
          variant="contained" 
          disabled={loading || !name || !scriptText || unfilled.length > 0}
        >
          {loading ? t('filmCrew.create.creating') : t('filmCrew.create.submit')}
        </Button>
      </DialogActions>
    </Dialog>
  );
};

export default CreateProductionDialog;
