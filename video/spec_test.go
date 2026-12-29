package main

import "testing"

func TestVideoIsFiftySeconds(t *testing.T) {
	if got := totalFrames(); got != 50*fps {
		t.Fatalf("コマ数 = %d、50 秒ぶんの %d ではない", got, 50*fps)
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
