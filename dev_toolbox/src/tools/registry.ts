import type { Component } from "vue";
import JsonFormat from "./JsonFormat.vue";
import JsonTreeView from "./JsonTreeView.vue";
import JsonCompareView from "./JsonCompareView.vue";
import JsonToCode from "./JsonToCode.vue";
import XmlJson from "./XmlJson.vue";
import Base64Tool from "./Base64Tool.vue";
import UrlTool from "./UrlTool.vue";
import HashTool from "./HashTool.vue";
import AesTool from "./AesTool.vue";
import JwtTool from "./JwtTool.vue";
import UnicodeTool from "./UnicodeTool.vue";
import HtmlEscape from "./HtmlEscape.vue";
import CodeFormat from "./CodeFormat.vue";
import TimestampTool from "./TimestampTool.vue";
import TextConvert from "./TextConvert.vue";
import ColorTool from "./ColorTool.vue";
import RegexTool from "./RegexTool.vue";
import CronTool from "./CronTool.vue";
import QrTool from "./QrTool.vue";
import PasswordTool from "./PasswordTool.vue";
import UuidTool from "./UuidTool.vue";
import HttpStatus from "./HttpStatus.vue";
import AsciiTable from "./AsciiTable.vue";
import UiSpec from "./UiSpec.vue";
import UnitConvert from "./UnitConvert.vue";
import FlexEditor from "./FlexEditor.vue";
import ColorScheme from "./ColorScheme.vue";
import PaletteTool from "./PaletteTool.vue";
import GradientTool from "./GradientTool.vue";
import TradColor from "./TradColor.vue";
import WebSafe from "./WebSafe.vue";
import ImagePicker from "./ImagePicker.vue";
import SpriteTool from "./SpriteTool.vue";
import ImageConvert from "./ImageConvert.vue";
import ImageOverlay from "./ImageOverlay.vue";
import ImageBase64 from "./ImageBase64.vue";
import ImageCompress from "./ImageCompress.vue";
import ImageResize from "./ImageResize.vue";
import IconGen from "./IconGen.vue";
import CssNeon from "./CssNeon.vue";
import Css3dCard from "./Css3dCard.vue";
import TextDiffTool from "./TextDiffTool.vue";
import MarkdownTool from "./MarkdownTool.vue";
import UrlQueryTool from "./UrlQueryTool.vue";
import YamlJsonTool from "./YamlJsonTool.vue";
import FakeDataTool from "./FakeDataTool.vue";
import WordCountTool from "./WordCountTool.vue";
import TextCleanTool from "./TextCleanTool.vue";
import ListProcessTool from "./ListProcessTool.vue";
import CsvTool from "./CsvTool.vue";
import LifeUnitTool from "./LifeUnitTool.vue";
import CountdownTool from "./CountdownTool.vue";
import TodoTool from "./TodoTool.vue";
import RandomPickTool from "./RandomPickTool.vue";
import PomodoroTool from "./PomodoroTool.vue";
import DateCalcTool from "./DateCalcTool.vue";
import IncomeTaxTool from "./IncomeTaxTool.vue";
import MortgageTool from "./MortgageTool.vue";
import KinshipTool from "./KinshipTool.vue";
import IdCardTool from "./IdCardTool.vue";
import BillSplitTool from "./BillSplitTool.vue";
import BmiTool from "./BmiTool.vue";
import NotepadTool from "./NotepadTool.vue";
import MediaParseTool from "./MediaParseTool.vue";

export const toolRegistry: Record<string, Component> = {
  "json-format": JsonFormat,
  "json-tree": JsonTreeView,
  "json-compare": JsonCompareView,
  "json-diff": JsonCompareView,
  "json-code": JsonToCode,
  "xml-json": XmlJson,
  "yaml-json": YamlJsonTool,
  base64: Base64Tool,
  url: UrlTool,
  "url-query": UrlQueryTool,
  hash: HashTool,
  aes: AesTool,
  jwt: JwtTool,
  unicode: UnicodeTool,
  "html-escape": HtmlEscape,
  "sql-format": CodeFormat,
  "html-format": CodeFormat,
  "css-format": CodeFormat,
  "xml-format": CodeFormat,
  timestamp: TimestampTool,
  rmb: TextConvert,
  case: TextConvert,
  width: TextConvert,
  pinyin: TextConvert,
  zh: TextConvert,
  color: ColorTool,
  "ui-spec": UiSpec,
  "unit-convert": UnitConvert,
  "flex-editor": FlexEditor,
  "color-scheme": ColorScheme,
  palette: PaletteTool,
  gradient: GradientTool,
  "trad-color": TradColor,
  "web-safe": WebSafe,
  "image-picker": ImagePicker,
  sprite: SpriteTool,
  "image-convert": ImageConvert,
  "image-overlay": ImageOverlay,
  "image-base64": ImageBase64,
  "image-compress": ImageCompress,
  "image-resize": ImageResize,
  "icon-gen": IconGen,
  "css-neon": CssNeon,
  "css-3d-card": Css3dCard,
  regex: RegexTool,
  "text-diff": TextDiffTool,
  markdown: MarkdownTool,
  "fake-data": FakeDataTool,
  cron: CronTool,
  qrcode: QrTool,
  password: PasswordTool,
  uuid: UuidTool,
  "word-count": WordCountTool,
  "text-clean": TextCleanTool,
  "list-process": ListProcessTool,
  "csv-json": CsvTool,
  "life-unit": LifeUnitTool,
  countdown: CountdownTool,
  todo: TodoTool,
  "random-pick": RandomPickTool,
  pomodoro: PomodoroTool,
  "date-calc": DateCalcTool,
  "income-tax": IncomeTaxTool,
  mortgage: MortgageTool,
  kinship: KinshipTool,
  "id-card": IdCardTool,
  "bill-split": BillSplitTool,
  bmi: BmiTool,
  notepad: NotepadTool,
  "media-parse": MediaParseTool,
  "http-status": HttpStatus,
  ascii: AsciiTable,
};

const formatModes: Record<string, "sql" | "html" | "css" | "xml"> = {
  "sql-format": "sql",
  "html-format": "html",
  "css-format": "css",
  "xml-format": "xml",
};

const convertModes: Record<string, "rmb" | "case" | "width" | "pinyin" | "zh"> = {
  rmb: "rmb",
  case: "case",
  width: "width",
  pinyin: "pinyin",
  zh: "zh",
};

export function toolProps(id: string): Record<string, string> {
  if (formatModes[id]) return { mode: formatModes[id] };
  if (convertModes[id]) return { mode: convertModes[id] };
  return {};
}
