package main

import "testing"

func TestVideoIsFiftySeconds(t *testing.T) {
	if got := totalFrames("intro"); got != 50*fps {
		t.Fatalf("コマ数 = %d、50 秒ぶんの %d ではない", got, 50*fps)
	}
}

func TestProblemVideosAreTwentySeconds(t *testing.T) {
	for _, name := range []string{"data-problem", "app-problem"} {
		if got := totalFrames(name); got != 20*fps {
			t.Fatalf("%s のコマ数 = %d、20 秒ぶんの %d ではない", name, got, 20*fps)
		}
	}
}

func TestScenesOfEachVideoFollowOneAnother(t *testing.T) {
	for name, scenes := range videos {
		at := 0.0
		for i, s := range scenes {
			if s.start != at || s.end <= s.start {
				t.Fatalf("%s の %d 番目の場面が前の場面につながっていない", name, i)
			}
			at = s.end
		}
	}
}

func TestFactsFileHasTheNumbersTheProblemVideosUse(t *testing.T) {
	f, err := loadFacts("facts.json")
	if err != nil {
		t.Fatal(err)
	}
	kinds := 0
	for _, n := range f.NamesByKind {
		kinds += n
	}
	if kinds != f.CropNames {
		t.Fatalf("作物名の種類ごとの数の合計 %d が、作物名の数 %d と合わない", kinds, f.CropNames)
	}
	results := 0
	for _, n := range f.JudgmentsByResult {
		results += n
	}
	if results != f.Judgments {
		t.Fatalf("判定の結果ごとの数の合計 %d が、判定の数 %d と合わない", results, f.Judgments)
	}
	if f.NamesCoveringWithExclusion > f.NamesCovering || f.CropRows == 0 || f.PairsReadingsDiffer > f.PairsWithBothRows {
		t.Fatalf("内訳が全体より大きい: %+v", f)
	}
}

func TestCommaGroupsDigitsByThree(t *testing.T) {
	for n, want := range map[int]string{0: "0", 45: "45", 3736: "3,736", 100272: "100,272", 180690: "180,690"} {
		if got := comma(n); got != want {
			t.Errorf("comma(%d) = %q、%q ではない", n, got, want)
		}
	}
}

func TestFactsFileHasTheNumbersTheScenesUse(t *testing.T) {
	f, err := loadFacts("facts.json")
	if err != nil {
		t.Fatal(err)
	}
	if f.NamesWithCropName > f.NamesCovering || f.CropPesticidesByName > f.CropPesticides || f.PairsByName > f.Pairs {
		t.Fatalf("内訳が全体より大きい: %+v", f)
	}
	if f.CropsMostlyUnderGroupNames > f.CropsWithPesticides || len(f.CropsWithoutOwnNameRow) > f.CropsWithPesticides {
		t.Fatalf("作物の内訳が全体より大きい: %+v", f)
	}
	if f.Crops == 0 || f.NamesCoveringMedian == 0 || f.NamesCoveringMedian > f.NamesCoveringMax {
		t.Fatalf("作物名の数が入っていない: %+v", f)
	}
	if len(shownNames(f)) == 0 {
		t.Fatal("表に出す作物名がない")
	}
}
