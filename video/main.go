// 紹介動画を Ebitengine で描いて mp4 にする。音は入れない。
//
// 使い方(リポジトリの根から):
//
//	go -C video run . --out ../src/noyaku/web/intro.mp4
//	go -C video run . --frames 60,300,600 --png-dir /tmp/stills   # 確認用の静止画
//
// 動きはコマ番号だけで決める(実時間に依らない)。1920×1080 の絵を1コマずつ読み出し、
// ffmpeg へ生の RGBA で渡す。数字は facts.json(python -m noyaku.video_facts で作る)から読む。
// macOS では Ebitengine にウィンドウが要るので、小さいウィンドウが開く。
package main

import (
	"errors"
	"flag"
	"fmt"
	"image"
	"image/png"
	"io"
	"log"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"

	"github.com/hajimehoshi/ebiten/v2"
)

const (
	outW = 1920
	outH = 1080
	fps  = 30
)

type game struct {
	facts   facts
	video   string
	total   int
	frame   int
	out     string
	stills  map[int]bool
	pngDir  string
	canvas  *ebiten.Image
	pixels  []byte
	encoder *exec.Cmd
	pipe    io.WriteCloser
	ffmpeg  string
}

func (g *game) startEncoder() error {
	if err := os.MkdirAll(filepath.Dir(g.out), 0o755); err != nil {
		return err
	}
	g.encoder = exec.Command(g.ffmpeg, "-y", "-loglevel", "error",
		"-f", "rawvideo", "-pix_fmt", "rgba", "-s", fmt.Sprintf("%dx%d", outW, outH),
		"-r", strconv.Itoa(fps), "-i", "-",
		"-an", "-c:v", "libx264", "-preset", "slow", "-crf", "23", "-pix_fmt", "yuv420p",
		"-movflags", "+faststart", g.out)
	g.encoder.Stderr = os.Stderr
	pipe, err := g.encoder.StdinPipe()
	if err != nil {
		return err
	}
	g.pipe = pipe
	return g.encoder.Start()
}

func (g *game) finishEncoder() error {
	if g.encoder == nil {
		return nil
	}
	if err := g.pipe.Close(); err != nil {
		return err
	}
	err := g.encoder.Wait()
	g.encoder, g.pipe = nil, nil
	return err
}

// Update は1回で1コマを描いて書き出す。
func (g *game) Update() error {
	if g.frame >= g.total {
		if err := g.finishEncoder(); err != nil {
			return err
		}
		return ebiten.Termination
	}
	if g.frame == 0 && g.out != "" {
		if err := g.startEncoder(); err != nil {
			return err
		}
	}
	if g.out != "" || g.stills[g.frame] {
		drawFrame(g.canvas, g.video, g.facts, float64(g.frame))
		g.canvas.ReadPixels(g.pixels)
		if g.out != "" {
			if _, err := g.pipe.Write(g.pixels); err != nil {
				return fmt.Errorf("ffmpeg へ書けない: %w", err)
			}
		} else if err := writePNG(filepath.Join(g.pngDir, fmt.Sprintf("frame_%04d.png", g.frame)), g.pixels); err != nil {
			return err
		}
	}
	g.frame++
	return nil
}

func (g *game) Draw(screen *ebiten.Image) {
	op := &ebiten.DrawImageOptions{Filter: ebiten.FilterLinear}
	w, h := screen.Bounds().Dx(), screen.Bounds().Dy()
	op.GeoM.Scale(float64(w)/outW, float64(h)/outH)
	screen.DrawImage(g.canvas, op)
}

func (g *game) Layout(int, int) (int, int) { return 480, 270 }

func writePNG(path string, pixels []byte) error {
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return err
	}
	img := &image.RGBA{Pix: pixels, Stride: outW * 4, Rect: image.Rect(0, 0, outW, outH)}
	f, err := os.Create(path)
	if err != nil {
		return err
	}
	defer f.Close()
	return png.Encode(f, img)
}

func parseFrames(s string) (map[int]bool, error) {
	out := map[int]bool{}
	for _, part := range strings.Split(s, ",") {
		n, err := strconv.Atoi(strings.TrimSpace(part))
		if err != nil {
			return nil, fmt.Errorf("--frames はコマ番号をカンマで区切る: %q", s)
		}
		out[n] = true
	}
	return out, nil
}

func defaultFontDir() string {
	if dir := os.Getenv("NOYAKU_FONT_DIR"); dir != "" {
		return dir
	}
	home, _ := os.UserHomeDir()
	return filepath.Join(home, "Library", "Fonts")
}

func main() {
	out := flag.String("out", "", "出力先(mp4)")
	frames := flag.String("frames", "", "静止画にするコマ番号(カンマ区切り)。--png-dir と一緒に使う")
	pngDir := flag.String("png-dir", "", "静止画を書き出すフォルダ")
	factsPath := flag.String("facts", "facts.json", "動画に出す数字の JSON")
	fonts := flag.String("fonts", defaultFontDir(), "NotoSansCJKjp-{Regular,Bold}.otf のあるフォルダ")
	ffmpeg := flag.String("ffmpeg", "ffmpeg", "ffmpeg の場所")
	video := flag.String("video", "intro", "書き出す動画(intro、data-problem、app-problem)")
	flag.Parse()
	if _, ok := videos[*video]; !ok {
		log.Fatalf("--video は intro、data-problem、app-problem のどれか: %q", *video)
	}

	f, err := loadFacts(*factsPath)
	if err != nil {
		log.Fatal(err)
	}
	if err := loadFonts(*fonts); err != nil {
		log.Fatal(err)
	}
	g := &game{facts: f, video: *video, total: totalFrames(*video), canvas: ebiten.NewImage(outW, outH),
		pixels: make([]byte, outW*outH*4), ffmpeg: *ffmpeg}
	switch {
	case *frames != "":
		stills, err := parseFrames(*frames)
		if err != nil {
			log.Fatal(err)
		}
		if *pngDir == "" {
			log.Fatal("--frames には --png-dir が要る")
		}
		g.stills, g.pngDir = stills, *pngDir
	case *out != "":
		g.out = *out
	default:
		log.Fatal("--out か --frames を指定する")
	}
	ebiten.SetWindowSize(480, 270)
	ebiten.SetWindowTitle("動画を書き出しています")
	ebiten.SetTPS(ebiten.SyncWithFPS)
	ebiten.SetVsyncEnabled(false)
	ebiten.SetRunnableOnUnfocused(true)
	if err := ebiten.RunGame(g); err != nil && !errors.Is(err, ebiten.Termination) {
		_ = g.finishEncoder()
		log.Fatal(err)
	}
	if g.out != "" {
		log.Printf("wrote %s(%d コマ = %.1f 秒)", g.out, g.total, float64(g.total)/fps)
	}
}
