package main

import (
	"fmt"
	"image/color"
	"math"

	"github.com/hajimehoshi/ebiten/v2"
)

// 場面の始まりと終わり(秒)。文言と時刻はここにまとめる。
const (
	titleStart, titleEnd     = 0.0, 3.0
	labelStart, labelEnd     = 3.0, 12.0
	missStart, missEnd       = 12.0, 22.5
	wideStart, wideEnd       = 22.5, 29.5
	solveStart, solveEnd     = 29.5, 40.5
	scaleStart, scaleEnd     = 40.5, 47.0
	closingStart, closingEnd = 47.0, 50.0

	siteTitle = "農薬適用作物LOD"
	siteURL   = "tsutsuhiro.github.io/noyaku-rules-lod"
	margin    = 140.0
	fade      = 12.0
)

// scene は、始まりと終わり(秒)と、その間の描き方。
type scene struct {
	start, end float64
	draw       func(*ebiten.Image, facts, float64, float64)
}

// videos は、動画の名前ごとの場面の並び。
var videos = map[string][]scene{
	"intro": {
		{titleStart, titleEnd, drawTitle},
		{labelStart, labelEnd, drawLabel},
		{missStart, missEnd, drawMiss},
		{wideStart, wideEnd, drawWide},
		{solveStart, solveEnd, drawSolve},
		{scaleStart, scaleEnd, drawScale},
		{closingStart, closingEnd, drawClosing},
	},
	"data-problem": {
		{0, 7, drawNameKinds},
		{7, 14, drawCombinations},
		{14, 20, drawJudged},
	},
	"app-problem": {
		{0, 9, drawTasks},
		{9, 13.5, drawEveryCrop},
		{13.5, 20, drawOneInput},
	},
}

func totalFrames(video string) int {
	scenes := videos[video]
	return int(sec(scenes[len(scenes)-1].end))
}

func drawFrame(dst *ebiten.Image, video string, f facts, frame float64) {
	dst.Fill(paper)
	scenes := videos[video]
	for i, s := range scenes {
		if frame < sec(s.start) || frame >= sec(s.end) {
			continue
		}
		a := window(frame, sec(s.start), sec(s.end), fade)
		if i == 0 {
			a = 1 - ramp(frame, sec(s.end)-fade, fade)
		}
		if i == len(scenes)-1 {
			a = ramp(frame, sec(s.start), fade)
		}
		s.draw(dst, f, frame-sec(s.start), a)
	}
}

// headline は場面の見出し。札(課題・解決など)と1文。
func headline(dst *ebiten.Image, tag string, tagColor color.NRGBA, s string, a float64) {
	w := textWidth(tag, 34, true) + 44
	roundRect(dst, margin, 84, w, 58, 29, alpha(tagColor, a))
	label(dst, tag, margin+w/2, 91, 34, true, alpha(panel, a), center)
	label(dst, s, margin+w+28, 78, 48, true, alpha(ink, a), left)
	rect(dst, margin, 168, outW-2*margin, 3, alpha(line, a))
}

func drawTitle(dst *ebiten.Image, f facts, t, a float64) {
	in := easeOut(ramp(t, 6, 24))
	label(dst, siteTitle, outW/2, 380-20*(1-in), 84, true, alpha(ink, a*in), center)
	rect(dst, outW/2-60, 520, 120, 6, alpha(green, a*ramp(t, 20, 15)))
	sub := easeOut(ramp(t, 30, 24))
	label(dst, "この農薬は、この作物に使えるか。", outW/2, 570, 46, false, alpha(ink, a*sub), center)
	label(dst, "適用表の作物名を、どの作物が対象かまで読み解いたデータ", outW/2, 650, 40, false, alpha(muted, a*sub), center)
}

// shownNames は、画面の表に出す作物名(対象になるものから、種類の違うものを選ぶ)。
func shownNames(f facts) []cropName {
	var out []cropName
	add := func(keep func(cropName) bool, limit int) {
		n := 0
		for _, c := range f.Names {
			if c.Result == "covering" && keep(c) && n < limit {
				out = append(out, c)
				n++
			}
		}
	}
	add(func(c cropName) bool { return c.HasCropName }, 2)
	add(func(c cropName) bool { return c.PlainGroup }, 3)
	add(func(c cropName) bool { return !c.HasCropName && !c.PlainGroup && c.Level > 0 }, 2)
	return out
}

func drawLabel(dst *ebiten.Image, f facts, t, a float64) {
	headline(dst, "課題", orange, "適用表には、作物群の名前で書かれた農薬がある", a)
	names := shownNames(f)
	const x, y, w, rowH = margin, 250.0, 900.0, 74.0
	h := 92 + rowH*float64(len(names)+1)
	roundRect(dst, x, y, w, h, 14, alpha(line, a))
	roundRect(dst, x+2, y+2, w-4, h-4, 12, alpha(panel, a))
	label(dst, "農薬の適用表に書かれる作物名", x+36, y+26, 32, true, alpha(muted, a), left)
	found := ramp(t, sec(4.2), 15)
	for i, c := range names {
		in := easeOut(ramp(t, 15+float64(i)*5, 15))
		ry := y + 92 + rowH*float64(i)
		rect(dst, x+2, ry, w-4, 1, alpha(line, a*in))
		textColor := ink
		if c.HasCropName {
			roundRect(dst, x+16, ry+8, w-32, rowH-14, 10, alpha(mix(panel, color.NRGBA{0xdf, 0xef, 0xe2, 0xff}, found), a*in))
			if found > 0 {
				label(dst, "見つかる", x+w-36, ry+18, 30, true, alpha(green, a*found), right)
			}
		} else {
			textColor = mix(ink, gray, found)
			if found > 0 {
				label(dst, "見落とす", x+w-36, ry+18, 30, true, alpha(orange, a*found), right)
			}
		}
		label(dst, clip(c.Name, 36, false, w-300), x+36, ry+14, 36, false, alpha(textColor, a*in), left)
	}
	rest := f.NamesCovering - len(names)
	ry := y + 92 + rowH*float64(len(names))
	rect(dst, x+2, ry, w-4, 1, alpha(line, a))
	label(dst, fmt.Sprintf("… ほか %d 件", rest), x+36, ry+16, 32, false, alpha(muted, a*ramp(t, 50, 15)), left)

	// 右: 作物の名前で調べる
	const sx, sw = 1120.0, 660.0
	box := ramp(t, sec(1.5), 15)
	label(dst, "作物の名前で調べると", sx, 260, 36, false, alpha(muted, a*box), left)
	roundRect(dst, sx, 320, sw, 92, 46, alpha(green, a*box))
	roundRect(dst, sx+4, 324, sw-8, 84, 42, alpha(panel, a*box))
	runes := []rune(f.Crop)
	typed := int(math.Floor(ramp(t, sec(2.2), sec(1.4)) * float64(len(runes))))
	label(dst, string(runes[:typed]), sx+44, 338, 44, true, alpha(ink, a*box), left)
	if typed < len(runes) && int(t/8)%2 == 0 {
		rect(dst, sx+48+textWidth(string(runes[:typed]), 44, true), 342, 3, 50, alpha(ink, a*box))
	}
	big := easeOut(ramp(t, sec(5.6), 20))
	num := fmt.Sprintf("%d", f.NamesWithCropName)
	label(dst, num, sx, 470, 220, true, alpha(green, a*big), left)
	nw := textWidth(num, 220, true)
	label(dst, fmt.Sprintf("/ %d 件", f.NamesCovering), sx+nw+24, 580, 84, true, alpha(ink, a*big), left)
	label(dst, f.Crop+"が対象になる作物名のうち、", sx, 740, 34, false, alpha(ink, a*big), left)
	label(dst, "名前に「"+f.Crop+"」と書かれているもの", sx, 790, 34, false, alpha(ink, a*big), left)
}

// dots は、農薬1件を1つの点にした格子。
func dots(dst *ebiten.Image, n, cols int, x, y, step, r float64, paint func(i int) color.NRGBA) {
	for i := 0; i < n; i++ {
		cx := x + float64(i%cols)*step + r
		cy := y + float64(i/cols)*step + r
		circle(dst, cx, cy, r, paint(i))
	}
}

func drawMiss(dst *ebiten.Image, f facts, t, a float64) {
	headline(dst, "課題", orange, "作物の名前で調べると、作物群の名前で書かれた農薬を見落とす", a)
	n, own := f.CropPesticides, f.CropPesticidesByName
	missed := n - own
	const cols, step, r = 27, 25.0, 8.5
	appear := ramp(t, 10, sec(1.6))
	toGreen := ramp(t, sec(3.0), sec(1.2))
	toOrange := ramp(t, sec(5.2), sec(1.0))
	dots(dst, n, cols, margin, 232, step, r, func(i int) color.NRGBA {
		c := gray
		if i < own {
			c = mix(gray, green, clamp01(toGreen*float64(own)/float64(i+1)))
		} else {
			c = mix(gray, orange, clamp01(toOrange*float64(missed)/float64(i-own+1)))
		}
		return alpha(c, a*clamp01(appear*float64(n)/float64(i+1)))
	})

	const rx = 900.0
	label(dst, f.Crop+"が対象の農薬(点1つが1件)", rx, 226, 38, false, alpha(muted, a*appear), left)
	shown := int(math.Round(float64(n) * easeOut(appear)))
	label(dst, comma(shown), rx, 270, 150, true, alpha(ink, a*appear), left)
	label(dst, "件", rx+textWidth(comma(n), 150, true)+18, 366, 60, true, alpha(ink, a*appear), left)

	g := easeOut(toGreen)
	circle(dst, rx+16, 508, 14, alpha(green, a*g))
	label(dst, "作物の名前の行がある", rx+46, 484, 36, false, alpha(ink, a*g), left)
	label(dst, comma(own)+" 件", rx+46, 532, 64, true, alpha(green, a*g), left)

	o := easeOut(toOrange)
	circle(dst, rx+16, 664, 14, alpha(orange, a*o))
	label(dst, "作物群の名前だけで書かれている", rx+46, 640, 36, false, alpha(ink, a*o), left)
	label(dst, fmt.Sprintf("%s 件(%d%%)", comma(missed), int(math.Round(100*float64(missed)/float64(n)))),
		rx+46, 688, 64, true, alpha(orange, a*o), left)

	// 下: すべての作物での割合(棒の長さが割合)
	all := ramp(t, sec(6.6), 20)
	share := float64(f.PairsByName) / float64(f.Pairs)
	const by, bw, bh = 868.0, outW - 2*margin, 46.0
	grow := easeOut(ramp(t, sec(7.0), 30))
	label(dst, "すべての作物では(対象になる作物と農薬の組 "+comma(f.Pairs)+")", margin, by-54, 34, false, alpha(ink, a*all), left)
	rect(dst, margin, by, bw*grow, bh, alpha(orange, a*all))
	rect(dst, margin, by, bw*share*grow, bh, alpha(green, a*all))
	label(dst, fmt.Sprintf("作物の名前の行がある %d%%", int(math.Round(100*share))), margin, by+bh+10, 32, true, alpha(green, a*all*grow), left)
	label(dst, fmt.Sprintf("作物群の名前だけ %d%%(%s 組)", int(math.Round(100*(1-share))), comma(f.Pairs-f.PairsByName)),
		margin+bw, by+bh+10, 32, true, alpha(orange, a*all*grow), right)
}

// familiar は、作物の名前の行が1つもない作物から、例に出す名前を選ぶ。
func familiar(f facts) string {
	out := ""
	for _, want := range []string{"ゆず", "レモン"} {
		for _, name := range f.CropsWithoutOwnNameRow {
			if name == want {
				if out != "" {
					out += "、"
				}
				out += name
			}
		}
	}
	if out == "" {
		return ""
	}
	return "(" + out + "など)"
}

// drawWide は、見落としと読む手間の大きさを、すべての作物で数えた結果。
func drawWide(dst *ebiten.Image, f facts, t, a float64) {
	headline(dst, "課題", orange, "この見落としは、ほとんどの作物で起きる", a)
	items := []struct {
		number, unit, name, note string
		c                        color.NRGBA
	}{
		{fmt.Sprintf("%s / %s", comma(f.CropsMostlyUnderGroupNames), comma(f.CropsWithPesticides)), "作物",
			"対象になる農薬の9割以上が、", "作物群の名前だけで書かれている", orange},
		{comma(len(f.CropsWithoutOwnNameRow)), "作物",
			"作物の名前の行が1つもない", familiar(f), orange},
		{comma(f.NamesCoveringMedian), "件",
			"1つの作物を対象に含む作物名(中央値)", fmt.Sprintf("多い作物では %s 件", comma(f.NamesCoveringMax)), ink},
		{comma(f.CropNames * f.Crops), "通り",
			fmt.Sprintf("作物名 %s 件 × 作物 %s 件", comma(f.CropNames), comma(f.Crops)), "対象かどうかを決める組み合わせ", ink},
	}
	const w, h, gapX, gapY, top = 800.0, 330.0, 40.0, 36.0, 220.0
	for i, item := range items {
		in := easeOut(ramp(t, 12+float64(i)*20, 20))
		x := margin + (w+gapX)*float64(i%2)
		y := top + (h+gapY)*float64(i/2) + 20*(1-in)
		roundRect(dst, x, y, w, h, 16, alpha(line, a*in))
		roundRect(dst, x+2, y+2, w-4, h-4, 14, alpha(panel, a*in))
		rect(dst, x+2, y+24, 8, h-48, alpha(item.c, a*in))
		label(dst, item.number, x+48, y+28, 104, true, alpha(item.c, a*in), left)
		label(dst, item.unit, x+48+textWidth(item.number, 104, true)+18, y+84, 44, true, alpha(item.c, a*in), left)
		label(dst, item.name, x+48, y+190, 36, false, alpha(ink, a*in), left)
		label(dst, item.note, x+48, y+244, 36, false, alpha(ink, a*in), left)
	}
}

func drawSolve(dst *ebiten.Image, f facts, t, a float64) {
	headline(dst, "解決", green, "作物名ごとに、どの作物が対象かを、あらかじめ判定", a)
	// 左: 作物を含む作物群を、外へ向かって囲んでいく
	var chain []string
	for _, c := range f.Names {
		if c.Result == "covering" && c.PlainGroup {
			chain = append(chain, c.Name)
		}
	}
	const cx, cy = 520.0, 500.0
	for i := len(chain) - 1; i >= 0; i-- {
		in := easeOut(ramp(t, 30+float64(i)*22, 22))
		w := 330 + 150*float64(i+1)
		h := 110 + 124*float64(i+1)
		roundRect(dst, cx-w/2, cy-h/2+30, w, h, 22, alpha(green, a*in))
		roundRect(dst, cx-w/2+3, cy-h/2+33, w-6, h-6, 19, alpha(mix(panel, color.NRGBA{0xee, 0xf6, 0xef, 0xff}, float64(i)/3), a*in))
		label(dst, clip(chain[i], 30, true, w-48), cx-w/2+26, cy-h/2+44, 30, true, alpha(green, a*in), left)
	}
	in := easeOut(ramp(t, 8, 20))
	roundRect(dst, cx-150, cy-10, 300, 80, 40, alpha(green, a*in))
	label(dst, f.Crop, cx, cy+4, 40, true, alpha(panel, a*in), center)

	// 右: 判定の数
	const rx = 1010.0
	tile := func(i int, n int, name, note string, c color.NRGBA) {
		in := easeOut(ramp(t, sec(3.4)+float64(i)*14, 18))
		y := 232 + 150*float64(i)
		roundRect(dst, rx, y, 770, 132, 14, alpha(line, a*in))
		roundRect(dst, rx+2, y+2, 766, 128, 12, alpha(panel, a*in))
		rect(dst, rx+2, y+16, 8, 100, alpha(c, a*in))
		label(dst, comma(n), rx+190, y+14, 84, true, alpha(c, a*in), right)
		label(dst, "件", rx+200, y+62, 34, true, alpha(c, a*in), left)
		label(dst, name, rx+270, y+22, 40, true, alpha(ink, a*in), left)
		label(dst, note, rx+270, y+76, 28, false, alpha(muted, a*in), left)
	}
	tile(0, f.NamesCovering, "対象", "作物群の名前も含めて、すべて", green)
	tile(1, f.NamesExcluded, "対象外", "「〜を除く」で除かれているなど", muted)
	tile(2, f.NamesUndecided, "判断できない", "ラベルで確認する作物名として示す", orange)
	label(dst, "判定ごとに、根拠(通知の Q&A の項目)と URI",
		rx, 692, 32, false, alpha(ink, a*ramp(t, sec(5.6), 15)), left)

	// 下: 見つかる農薬が、すべてになる
	n, own := f.CropPesticides, f.CropPesticidesByName
	bar := ramp(t, sec(7.0), 18)
	fill := easeOut(ramp(t, sec(8.0), 36))
	const by, bw, bh = 868.0, outW - 2*margin, 46.0
	label(dst, f.Crop+"が対象の農薬のうち、見つかる数", margin, by-54, 34, false, alpha(ink, a*bar), left)
	rect(dst, margin, by, bw, bh, alpha(orange, a*bar*(1-fill)))
	share := lerp(float64(own)/float64(n), 1, fill)
	rect(dst, margin, by, bw*share, bh, alpha(green, a*bar))
	now := int(math.Round(lerp(float64(own), float64(n), fill)))
	label(dst, fmt.Sprintf("%s / %s 件", comma(now), comma(n)), margin+bw, by-70, 54, true, alpha(green, a*bar), right)
	label(dst, fmt.Sprintf("作物の名前で調べる: %s 件  →  このデータで調べる: %s 件", comma(own), comma(n)),
		margin, by+bh+10, 32, true, alpha(green, a*bar*fill), left)
}

func drawScale(dst *ebiten.Image, f facts, t, a float64) {
	headline(dst, "データ", green, "収録しているデータ("+f.Snapshot+" 時点)", a)
	items := []struct {
		n    int
		unit string
		name string
	}{
		{f.Pesticides, "件", "農薬"},
		{f.Rows, "行", "適用表"},
		{f.CropNames, "件", "適用表の作物名"},
		{f.Judgments, "組", "作物名と作物の判定"},
	}
	const w, gap, y, h = 380.0, 40.0, 300.0, 300.0
	for i, item := range items {
		in := easeOut(ramp(t, 10+float64(i)*8, 20))
		x := margin + (w+gap)*float64(i)
		roundRect(dst, x, y+20*(1-in), w, h, 16, alpha(line, a*in))
		roundRect(dst, x+2, y+2+20*(1-in), w-4, h-4, 14, alpha(panel, a*in))
		count := int(math.Round(float64(item.n) * easeOut(ramp(t, 14+float64(i)*8, 40))))
		label(dst, comma(count), x+w/2, y+48, 78, true, alpha(green, a*in), center)
		label(dst, item.unit, x+w/2, y+158, 34, true, alpha(green, a*in), center)
		label(dst, item.name, x+w/2, y+222, 36, false, alpha(ink, a*in), center)
	}
	note := ramp(t, sec(2.6), 18)
	label(dst, "すべての判定に、根拠と URI を付けて公開", outW/2, 660, 44, true, alpha(ink, a*note), center)
	label(dst, "HTML・Turtle・JSON-LD で開ける Linked Open Data(CC BY 4.0)", outW/2, 732, 36, false, alpha(muted, a*note), center)
	found := easeOut(ramp(t, sec(3.4), 24))
	label(dst, fmt.Sprintf("見つかる作物と農薬の組: %s 組 → %s 組(%.1f 倍)", comma(f.PairsByName), comma(f.Pairs),
		float64(f.Pairs)/float64(f.PairsByName)), outW/2, 846, 52, true, alpha(green, a*found), center)
}

func drawClosing(dst *ebiten.Image, f facts, t, a float64) {
	label(dst, siteTitle, outW/2, 360, 76, true, alpha(ink, a), center)
	rect(dst, outW/2-60, 484, 120, 6, alpha(green, a))
	label(dst, siteURL, outW/2, 530, 44, false, alpha(green, a), center)
	label(dst, "農薬を使う前には、必ずその農薬のラベルで使い方を確認してください。", outW/2, 700, 32, false, alpha(muted, a), center)
	label(dst, "出典:「農薬登録情報提供システム」(農林水産省)を加工して作成。農林水産省が作成・保証したものではありません。",
		outW/2, 752, 26, false, alpha(muted, a), center)
}
