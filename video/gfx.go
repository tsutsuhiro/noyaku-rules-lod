package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"image/color"
	"math"
	"os"
	"path/filepath"
	"strconv"

	"github.com/hajimehoshi/ebiten/v2"
	"github.com/hajimehoshi/ebiten/v2/text/v2"
	"github.com/hajimehoshi/ebiten/v2/vector"
)

// --- 数字(facts.json) ---

type cropName struct {
	Name        string `json:"name"`
	Result      string `json:"result"`
	Level       int    `json:"level"`
	HasCropName bool   `json:"has_crop_name"`
	PlainGroup  bool   `json:"plain_group"`
}

type facts struct {
	Snapshot             string     `json:"snapshot"`
	Crop                 string     `json:"crop"`
	Names                []cropName `json:"names"`
	NamesCovering        int        `json:"names_covering"`
	NamesWithCropName    int        `json:"names_with_crop_name"`
	NamesExcluded        int        `json:"names_excluded"`
	NamesUndecided       int        `json:"names_undecided"`
	CropPesticides       int        `json:"crop_pesticides"`
	CropPesticidesByName int        `json:"crop_pesticides_by_own_name"`
	Pairs                int        `json:"pairs"`
	PairsByName          int        `json:"pairs_by_own_name"`
	Pesticides           int        `json:"pesticides"`
	Rows                 int        `json:"rows"`
	CropNames            int        `json:"crop_names"`
	Judgments            int        `json:"judgments"`
	Crops                int        `json:"crops"`
	CropsWithPesticides  int        `json:"crops_with_pesticides"`
	NamesCoveringMedian  int        `json:"names_covering_median"`
	NamesCoveringMax     int        `json:"names_covering_max"`
	// 対象になる農薬の9割以上が、作物群の名前だけで書かれている作物の数
	CropsMostlyUnderGroupNames int `json:"crops_mostly_under_group_names"`
	// 作物の名前の行が1つもない作物の名前
	CropsWithoutOwnNameRow []string `json:"crops_without_own_name_row"`
	// 作物名の種類ごとの数と、判定の結果ごとの数
	NamesByKind       map[string]int `json:"names_by_kind"`
	JudgmentsByResult map[string]int `json:"judgments_by_result"`
	// その作物に関係する行を持つ、作物と農薬の組
	PairsRelated        int `json:"pairs_related"`
	PairsWithBothRows   int `json:"pairs_with_both_rows"`
	PairsReadingsDiffer int `json:"pairs_readings_differ"`
	// 例の作物について: 関係する行、両方の行がある農薬、対象に含む作物名のうち「〜を除く」の付いたもの
	CropRows                   int `json:"crop_rows"`
	CropPesticidesWithBothRows int `json:"crop_pesticides_with_both_rows"`
	NamesCoveringWithExclusion int `json:"names_covering_with_exclusion"`
	// アプリケーションの表の最初の数行
	CropExamples []struct {
		Number     string `json:"number"`
		Name       string `json:"name"`
		Use        string `json:"use"`
		OwnNameRow bool   `json:"own_name_row"`
	} `json:"crop_examples"`
}

func loadFacts(path string) (facts, error) {
	var f facts
	data, err := os.ReadFile(path)
	if err != nil {
		return f, err
	}
	if err := json.Unmarshal(data, &f); err != nil {
		return f, err
	}
	if f.NamesCovering == 0 || f.CropPesticides == 0 || f.Pairs == 0 {
		return f, fmt.Errorf("%s に数字が入っていない", path)
	}
	return f, nil
}

// comma は 3 桁ごとに区切った数字。
func comma(n int) string {
	s := strconv.Itoa(n)
	out := ""
	for i, c := range s {
		if i > 0 && (len(s)-i)%3 == 0 {
			out += ","
		}
		out += string(c)
	}
	return out
}

// --- 動きの関数(コマ番号だけで決める) ---

func clamp01(v float64) float64 { return math.Max(0, math.Min(1, v)) }

func lerp(a, b, t float64) float64 { return a + (b-a)*t }

func easeOut(t float64) float64 { t = clamp01(t); return 1 - math.Pow(1-t, 3) }

// sec は t 秒のコマ番号。
func sec(t float64) float64 { return t * fps }

// ramp は f が start から dur コマかけて 0 → 1 になる値。
func ramp(f, start, dur float64) float64 { return clamp01((f - start) / dur) }

// window は [in, out] の間だけ 1 になり、前後 fade コマで出入りする値。
func window(f, in, out, fade float64) float64 {
	return math.Min(ramp(f, in, fade), 1-ramp(f, out-fade, fade))
}

// --- 色(サイトと同じ) ---

var (
	paper  = color.NRGBA{0xfb, 0xfb, 0xf8, 0xff}
	panel  = color.NRGBA{0xff, 0xff, 0xff, 0xff}
	ink    = color.NRGBA{0x1f, 0x29, 0x33, 0xff}
	muted  = color.NRGBA{0x5b, 0x67, 0x70, 0xff}
	line   = color.NRGBA{0xd9, 0xde, 0xe3, 0xff}
	green  = color.NRGBA{0x2f, 0x6b, 0x3a, 0xff}
	orange = color.NRGBA{0xd9, 0x6b, 0x1e, 0xff}
	gray   = color.NRGBA{0xc4, 0xca, 0xcf, 0xff}
)

func alpha(c color.NRGBA, a float64) color.NRGBA {
	c.A = uint8(math.Round(float64(c.A) * clamp01(a)))
	return c
}

func mix(a, b color.NRGBA, t float64) color.NRGBA {
	t = clamp01(t)
	f := func(x, y uint8) uint8 { return uint8(math.Round(lerp(float64(x), float64(y), t))) }
	return color.NRGBA{f(a.R, b.R), f(a.G, b.G), f(a.B, b.B), f(a.A, b.A)}
}

// --- 図形 ---

func rect(dst *ebiten.Image, x, y, w, h float64, c color.NRGBA) {
	if c.A == 0 || w <= 0 || h <= 0 {
		return
	}
	vector.FillRect(dst, float32(x), float32(y), float32(w), float32(h), c, true)
}

func circle(dst *ebiten.Image, x, y, r float64, c color.NRGBA) {
	if c.A == 0 || r <= 0 {
		return
	}
	vector.FillCircle(dst, float32(x), float32(y), float32(r), c, true)
}

// roundRect は角の丸い四角。
func roundRect(dst *ebiten.Image, x, y, w, h, r float64, c color.NRGBA) {
	if c.A == 0 || w <= 0 || h <= 0 {
		return
	}
	r = math.Min(r, math.Min(w, h)/2)
	var path vector.Path
	path.MoveTo(float32(x+r), float32(y))
	path.LineTo(float32(x+w-r), float32(y))
	path.ArcTo(float32(x+w), float32(y), float32(x+w), float32(y+r), float32(r))
	path.LineTo(float32(x+w), float32(y+h-r))
	path.ArcTo(float32(x+w), float32(y+h), float32(x+w-r), float32(y+h), float32(r))
	path.LineTo(float32(x+r), float32(y+h))
	path.ArcTo(float32(x), float32(y+h), float32(x), float32(y+h-r), float32(r))
	path.LineTo(float32(x), float32(y+r))
	path.ArcTo(float32(x), float32(y), float32(x+r), float32(y), float32(r))
	path.Close()
	op := &vector.DrawPathOptions{AntiAlias: true}
	op.ColorScale.ScaleWithColor(c)
	vector.FillPath(dst, &path, nil, op)
}

func stroke(dst *ebiten.Image, x0, y0, x1, y1, width float64, c color.NRGBA) {
	if c.A == 0 {
		return
	}
	vector.StrokeLine(dst, float32(x0), float32(y0), float32(x1), float32(y1), float32(width), c, true)
}

// --- 文字 ---

var regular, bold *text.GoTextFaceSource

func loadFonts(dir string) error {
	load := func(name string) (*text.GoTextFaceSource, error) {
		data, err := os.ReadFile(filepath.Join(dir, name))
		if err != nil {
			return nil, fmt.Errorf("フォントを読めない(--fonts でフォルダを指定する): %w", err)
		}
		return text.NewGoTextFaceSource(bytes.NewReader(data))
	}
	var err error
	if regular, err = load("NotoSansCJKjp-Regular.otf"); err != nil {
		return err
	}
	bold, err = load("NotoSansCJKjp-Bold.otf")
	return err
}

const (
	left = iota
	center
	right
)

func face(size float64, strong bool) *text.GoTextFace {
	src := regular
	if strong {
		src = bold
	}
	return &text.GoTextFace{Source: src, Size: size}
}

func textWidth(s string, size float64, strong bool) float64 {
	w, _ := text.Measure(s, face(size, strong), 0)
	return w
}

// label は (x, y) を上端にして文字を描く。align は x が左端・中央・右端のどれか。
func label(dst *ebiten.Image, s string, x, y, size float64, strong bool, c color.NRGBA, align int) {
	if c.A == 0 || s == "" {
		return
	}
	op := &text.DrawOptions{}
	op.GeoM.Translate(x, y)
	op.ColorScale.ScaleWithColor(c)
	switch align {
	case center:
		op.PrimaryAlign = text.AlignCenter
	case right:
		op.PrimaryAlign = text.AlignEnd
	}
	text.Draw(dst, s, face(size, strong), op)
}

// clip は幅に収まるように文字を切り、切ったら … を付ける。
func clip(s string, size float64, strong bool, width float64) string {
	if textWidth(s, size, strong) <= width {
		return s
	}
	runes := []rune(s)
	for len(runes) > 1 && textWidth(string(runes)+"…", size, strong) > width {
		runes = runes[:len(runes)-1]
	}
	return string(runes) + "…"
}
