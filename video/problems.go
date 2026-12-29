package main

import (
	"fmt"
	"image/color"
	"math"

	"github.com/hajimehoshi/ebiten/v2"
)

// 課題ごとの短い動画(データの課題、アプリケーションの課題)の場面。

// stat は、大きな数字と2行の説明を入れた札。
func stat(dst *ebiten.Image, x, y, w, h float64, number, unit, line1, line2 string, c color.NRGBA, a float64) {
	roundRect(dst, x, y, w, h, 16, alpha(line, a))
	roundRect(dst, x+2, y+2, w-4, h-4, 14, alpha(panel, a))
	rect(dst, x+2, y+22, 8, h-44, alpha(c, a))
	label(dst, number, x+44, y+18, 92, true, alpha(c, a), left)
	label(dst, unit, x+44+textWidth(number, 92, true)+16, y+68, 40, true, alpha(c, a), left)
	label(dst, line1, x+44, y+h-112, 32, false, alpha(ink, a), left)
	label(dst, line2, x+44, y+h-66, 32, false, alpha(ink, a), left)
}

// statRow は、数字を左に、2行の説明を右に置いた、横長の札。
func statRow(dst *ebiten.Image, x, y, w, h, textX float64, number, unit, line1, line2 string, c color.NRGBA, a float64) {
	roundRect(dst, x, y, w, h, 16, alpha(line, a))
	roundRect(dst, x+2, y+2, w-4, h-4, 14, alpha(panel, a))
	rect(dst, x+2, y+22, 8, h-44, alpha(c, a))
	label(dst, number, x+44, y+h/2-66, 88, true, alpha(c, a), left)
	label(dst, unit, x+44+textWidth(number, 88, true)+14, y+h/2-18, 38, true, alpha(c, a), left)
	label(dst, line1, x+textX, y+h/2-50, 30, false, alpha(ink, a), left)
	label(dst, line2, x+textX, y+h/2+2, 30, false, alpha(ink, a), left)
}

// nameKinds は、読み方が要る作物名の種類。facts.json の分類の名前と、動画に出す名前。
var nameKinds = []struct{ key, name string }{
	{"基本の作物群", "作物群の名前"},
	{"除外付き", "一部の作物を除いた名前"},
	{"条件付き", "条件の付いた名前"},
	{"条件と除外付き", "条件が付き、一部の作物を除いた名前"},
	{"別名・旧作物群・品種", "別名、廃止された作物群、品種名"},
	{"解釈未確定", "判断できない作物名"},
}

func drawNameKinds(dst *ebiten.Image, f facts, t, a float64) {
	headline(dst, "課題", orange, "適用表の作物名は、文字で書かれている", a)
	plain := f.Crops
	others := f.CropNames - plain
	in := easeOut(ramp(t, 8, 20))
	label(dst, comma(f.CropNames), margin, 196, 120, true, alpha(ink, a*in), left)
	label(dst, "通りの作物名", margin+textWidth(comma(f.CropNames), 120, true)+20, 262, 44, true, alpha(ink, a*in), left)

	const by, bw, bh = 372.0, outW - 2*margin, 46.0
	grow := easeOut(ramp(t, 24, 30))
	share := float64(plain) / float64(f.CropNames)
	rect(dst, margin, by, bw*grow, bh, alpha(orange, a))
	rect(dst, margin, by, bw*share*grow, bh, alpha(green, a))
	label(dst, fmt.Sprintf("作物の名前そのもの %s 件", comma(plain)), margin, by+bh+10, 32, true, alpha(green, a*grow), left)
	label(dst, fmt.Sprintf("読み方が要る名前 %s 件", comma(others)), margin+bw, by+bh+10, 32, true, alpha(orange, a*grow), right)

	most := 1
	for _, k := range nameKinds {
		most = max(most, f.NamesByKind[k.key])
	}
	const colW, rowH, top = 780.0, 150.0, 540.0
	for i, k := range nameKinds {
		in := easeOut(ramp(t, sec(2.0)+float64(i)*10, 18))
		x := margin + (colW+80)*float64(i/3)
		y := top + rowH*float64(i%3)
		n := f.NamesByKind[k.key]
		label(dst, k.name, x, y, 34, false, alpha(ink, a*in), left)
		label(dst, comma(n)+" 件", x+colW, y-8, 44, true, alpha(orange, a*in), right)
		rect(dst, x, y+62, colW, 10, alpha(line, a*in))
		rect(dst, x, y+62, colW*float64(n)/float64(most)*in, 10, alpha(orange, a*in))
	}
}

func drawCombinations(dst *ebiten.Image, f facts, t, a float64) {
	headline(dst, "課題", orange, "どの作物が対象かを、組み合わせごとに決めることになる", a)
	// 左: 作物名と作物の組み合わせを、格子で表す
	const gx, gy, cols, rows, step = margin, 300.0, 30, 22, 22.0
	fill := ramp(t, 10, sec(2.2))
	label(dst, fmt.Sprintf("作物名 %s 件", comma(f.CropNames)), gx, gy-58, 32, true, alpha(muted, a), left)
	for i := 0; i < cols*rows; i++ {
		on := clamp01(fill*float64(cols*rows)/float64(i+1) - 0.999)
		c := mix(line, orange, clamp01(on*1000))
		rect(dst, gx+float64(i%cols)*step, gy+float64(i/cols)*step, step-5, step-5, alpha(c, a))
	}
	label(dst, fmt.Sprintf("× 作物 %s 件", comma(f.Crops)), gx, gy+rows*step+14, 32, true, alpha(muted, a), left)
	total := f.CropNames * f.Crops
	shown := int(math.Round(float64(total) * easeOut(ramp(t, 10, sec(2.2)))))
	label(dst, comma(shown), gx, gy+rows*step+70, 104, true, alpha(orange, a), left)
	label(dst, "通り", gx+textWidth(comma(total), 104, true)+18, gy+rows*step+126, 44, true, alpha(orange, a), left)

	// 右: 読む手間を表す数字
	const rx, rw, rh = 880.0, 900.0, 218.0
	items := []struct{ number, unit, line1, line2 string }{
		{comma(f.NamesCoveringMedian), "件", "1つの作物を対象に含む作物名",
			fmt.Sprintf("中央値。多い作物では %s 件", comma(f.NamesCoveringMax))},
		{comma(f.PairsWithBothRows), "組", "作物そのものの名前の行と、",
			"作物群の名前の行の両方がある"},
		{comma(f.PairsReadingsDiffer), "組", "そのうち、行の比べ方によって、", "従う行が変わる"},
	}
	for i, item := range items {
		in := easeOut(ramp(t, sec(2.6)+float64(i)*16, 18))
		statRow(dst, rx, 232+(rh+22)*float64(i)+16*(1-in), rw, rh, 380, item.number, item.unit, item.line1, item.line2, ink, a*in)
	}
}

func drawJudged(dst *ebiten.Image, f facts, t, a float64) {
	headline(dst, "解決", green, "判定した結果を、根拠と URI を付けて公開", a)
	in := easeOut(ramp(t, 8, 20))
	count := int(math.Round(float64(f.Judgments) * easeOut(ramp(t, 8, 40))))
	label(dst, comma(count), margin, 210, 150, true, alpha(green, a*in), left)
	label(dst, "組を判定済み", margin+textWidth(comma(f.Judgments), 150, true)+24, 300, 52, true, alpha(green, a*in), left)
	label(dst, fmt.Sprintf("%s 通りのうち、関係のある組", comma(f.CropNames*f.Crops)), margin, 410, 36, false, alpha(muted, a*in), left)

	parts := []struct {
		key, name string
		c         color.NRGBA
	}{
		{"covering", "対象", green},
		{"excluded", "対象外", muted},
		{"undecided", "判断できない", orange},
	}
	const by, bw, bh = 520.0, outW - 2*margin, 56.0
	grow := easeOut(ramp(t, sec(1.4), 30))
	x := margin
	for i, p := range parts {
		n := f.JudgmentsByResult[p.key]
		w := bw * float64(n) / float64(f.Judgments) * grow
		rect(dst, x, by, w, bh, alpha(p.c, a))
		x += w
		tx := margin + 560*float64(i)
		circle(dst, tx+14, by+bh+62, 14, alpha(p.c, a*grow))
		label(dst, p.name, tx+42, by+bh+38, 36, false, alpha(ink, a*grow), left)
		label(dst, comma(n)+" 組", tx+42, by+bh+88, 60, true, alpha(p.c, a*grow), left)
	}
	found := easeOut(ramp(t, sec(2.8), 24))
	label(dst, fmt.Sprintf("見つかる作物と農薬の組: %s 組 → %s 組(%.1f 倍)", comma(f.PairsByName), comma(f.Pairs),
		float64(f.Pairs)/float64(f.PairsByName)), outW/2, 880, 52, true, alpha(green, a*found), center)
}

func drawTasks(dst *ebiten.Image, f facts, t, a float64) {
	headline(dst, "課題", orange, f.Crop+"に使える農薬を、漏れなく探すには", a)
	items := []struct{ number, unit, line1, line2 string }{
		{comma(f.NamesCovering), "件", "対象に含む作物名を、すべて調べる",
			fmt.Sprintf("名前に「%s」が入っているのは %s 件", f.Crop, comma(f.NamesWithCropName))},
		{comma(f.NamesCoveringWithExclusion), "件", "「〜を除く」と書かれた作物名ごとに、",
			f.Crop + "が除かれているかを読む"},
		{comma(f.CropRows), "行", "関係する適用表の行を読む", "使用時期や使用回数は、行ごとに書かれている"},
		{comma(f.CropPesticidesWithBothRows), "件", "作物そのものの名前の行と作物群の名前の行の",
			"両方がある農薬で、どちらの行に従うかを決める"},
	}
	const w, h, gapX, gapY, top = 800.0, 330.0, 40.0, 36.0, 220.0
	for i, item := range items {
		in := easeOut(ramp(t, 14+float64(i)*sec(1.3), 20))
		x := margin + (w+gapX)*float64(i%2)
		y := top + (h+gapY)*float64(i/2) + 20*(1-in)
		stat(dst, x, y, w, h, item.number, item.unit, item.line1, item.line2, orange, a*in)
	}
}

func drawEveryCrop(dst *ebiten.Image, f facts, t, a float64) {
	headline(dst, "課題", orange, "この作業を、作物ごと、農薬を選ぶたびに繰り返す", a)
	items := []struct{ number, unit, line1, line2 string }{
		{comma(f.NamesCoveringMedian), "件", "1つの作物を対象に含む", fmt.Sprintf("作物名(中央値)。最大 %s 件", comma(f.NamesCoveringMax))},
		{comma(f.CropsMostlyUnderGroupNames), fmt.Sprintf("/ %s 作物", comma(f.CropsWithPesticides)),
			"農薬の9割以上が、作物群の", "名前だけで書かれている"},
		{comma(len(f.CropsWithoutOwnNameRow)), "作物", "作物の名前の行が", "1つもない" + familiar(f)},
	}
	const w, h, gap = 520.0, 360.0, 40.0
	for i, item := range items {
		in := easeOut(ramp(t, 10+float64(i)*14, 20))
		stat(dst, margin+(w+gap)*float64(i), 380+20*(1-in), w, h, item.number, item.unit, item.line1, item.line2, orange, a*in)
	}
}

func drawOneInput(dst *ebiten.Image, f facts, t, a float64) {
	headline(dst, "解決", green, "作物の名前を1つ入れると、1つの表になる", a)
	// 入力の欄
	const sx, sw = margin, 700.0
	roundRect(dst, sx, 230, sw, 92, 46, alpha(green, a))
	roundRect(dst, sx+4, 234, sw-8, 84, 42, alpha(panel, a))
	runes := []rune(f.Crop)
	typed := int(math.Floor(ramp(t, 10, sec(1.0)) * float64(len(runes))))
	label(dst, string(runes[:typed]), sx+44, 248, 44, true, alpha(ink, a), left)
	read := easeOut(ramp(t, sec(1.5), 18))
	label(dst, fmt.Sprintf("作物名 %s 件と、適用表 %s 行を読む", comma(f.NamesCovering), comma(f.CropRows)),
		sx+sw+50, 252, 38, false, alpha(muted, a*read), left)

	// 見つかる農薬
	n, own := f.CropPesticides, f.CropPesticidesByName
	bar := ramp(t, sec(2.0), 18)
	fill := easeOut(ramp(t, sec(2.6), 36))
	const by, bw, bh = 470.0, outW - 2*margin, 56.0
	label(dst, f.Crop+"が対象の農薬", margin, by-58, 36, false, alpha(ink, a*bar), left)
	rect(dst, margin, by, bw, bh, alpha(line, a*bar))
	rect(dst, margin, by, bw*lerp(float64(own)/float64(n), 1, fill), bh, alpha(green, a*bar))
	now := int(math.Round(lerp(float64(own), float64(n), fill)))
	label(dst, comma(now)+" 件", margin+bw, by-104, 68, true, alpha(green, a*bar), right)
	label(dst, fmt.Sprintf("作物の名前で調べる: %s 件  →  このアプリケーション: %s 件(%.1f 倍)", comma(own), comma(n),
		float64(n)/float64(own)), margin, by+bh+14, 36, true, alpha(green, a*bar*fill), left)

	items := []struct{ number, unit, line1, line2 string }{
		{comma(f.CropPesticidesWithBothRows), "件", "両方の行がある農薬は、", "作物そのものの名前の行を示す"},
		{comma(f.Crops), "作物", "どの作物でも、", "同じように調べられる"},
		{comma(f.PairsRelated), "組", "農薬適用作物LOD の表と", "すべて照合。違い 0 件"},
	}
	const w, h, gap = 520.0, 290.0, 40.0
	for i, item := range items {
		in := easeOut(ramp(t, sec(3.6)+float64(i)*12, 18))
		stat(dst, margin+(w+gap)*float64(i), 650+16*(1-in), w, h, item.number, item.unit, item.line1, item.line2, green, a*in)
	}
}
