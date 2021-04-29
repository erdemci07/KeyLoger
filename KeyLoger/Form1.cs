using System;
using System.Drawing;
using System.Windows.Forms;

namespace KeyLoger {
    public partial class Form1 : DevExpress.XtraEditors.XtraForm {

        Timer t = new Timer();
        int WIDTH = 300, HEIGHT = 300, secHAND = 140, minHAND = 110, hrHAND = 80;
        int cx, cy;
        Bitmap bmp;
        Graphics g;
        public Form1() {
            InitializeComponent();
        }
        private void Form1_Load(object sender, EventArgs e) {
            bmp = new Bitmap(WIDTH + 1, HEIGHT + 1);
            cx = WIDTH / 2;
            cy = HEIGHT / 2;
            this.BackColor = Color.White;
            t.Interval = 1000;
            t.Tick += new EventHandler(this.t_Tick);
            t.Start();
        }
        private void t_Tick(object sender, EventArgs e) {
            g = Graphics.FromImage(bmp);
            int ss = DateTime.Now.Second;
            int mm = DateTime.Now.Minute;
            int hh = DateTime.Now.Hour;
            int[] handcoor = new int[2];

            g.Clear(Color.White);
            g.DrawEllipse(new Pen(Color.Black , 1f),0,0,WIDTH,HEIGHT);
            g.DrawString("12", new Font("Ariel", 12), Brushes.Black, new PointF(140, 3));
            g.DrawString("1", new Font("Ariel", 12), Brushes.Black, new PointF(218, 22));
            g.DrawString("2", new Font("Ariel", 12), Brushes.Black, new PointF(263, 70));
            g.DrawString("3", new Font("Ariel", 12), Brushes.Black, new PointF(285, 140));
            g.DrawString("4", new Font("Ariel", 12), Brushes.Black, new PointF(263, 212));
            g.DrawString("5", new Font("Ariel", 12), Brushes.Black, new PointF(218, 259));
            g.DrawString("6", new Font("Ariel", 12), Brushes.Black, new PointF(142, 279));
            g.DrawString("7", new Font("Ariel", 12), Brushes.Black, new PointF(70, 259));
            g.DrawString("8", new Font("Ariel", 12), Brushes.Black, new PointF(22, 212));
            g.DrawString("9", new Font("Ariel", 12), Brushes.Black, new PointF(1, 140));
            g.DrawString("10", new Font("Ariel", 12), Brushes.Black, new PointF(22, 70));
            g.DrawString("11", new Font("Ariel", 12), Brushes.Black, new PointF(70, 22));
            //g.DrawLine(new Pen(Color.Red, 1f), new Point(cx, cy), new Point(handcoor[0], handcoor[1]));

            handcoor = msCoord(ss, secHAND);
            g.DrawLine(new Pen(Color.Red, 1f), new Point(cx, cy), new Point(handcoor[0], handcoor[1]));
            handcoor = msCoord(mm, minHAND);
            g.DrawLine(new Pen(Color.Blue, 2f), new Point(cx, cy), new Point(handcoor[0], handcoor[1]));
            handcoor = hrCoord(hh%12,mm, hrHAND);
            g.DrawLine(new Pen(Color.Gray, 3f), new Point(cx, cy), new Point(handcoor[0], handcoor[1]));
            pictureBox1.Image = bmp;
            this.Text = "Analog Clock -" + hh + ":" + mm + ":" + ss;
            g.Dispose();
        }
        private int[] msCoord(int val, int hlen) {
            int[] coord = new int[2];
            val *= 6;
            if (val >= 0 && val <= 180) {
                coord[0] = cx + (int)(hlen * Math.Sin(Math.PI * val / 180));
                coord[1] = cy - (int)(hlen * Math.Cos(Math.PI * val / 180));
            }
            else {
                coord[0] = cx - (int)(hlen * -Math.Sin(Math.PI * val / 180));
                coord[1] = cy - (int)(hlen * Math.Cos(Math.PI * val / 180));
            }
            return coord;
        }
        private int[] hrCoord(int hval, int mval, int hlen) {
            int[] coord = new int[2];
            int val = (int)((hval * 30) + (mval * 0.5));
            if (val >= 0 && val <= 180)  {
                coord[0] = cx + (int)(hlen * Math.Sin(Math.PI * val / 180));
                coord[1] = cy - (int)(hlen * Math.Cos(Math.PI * val / 180));
            }
            else{
                coord[0] = cx - (int)(hlen * -Math.Sin(Math.PI * val / 180));
                coord[1] = cy- (int)(hlen * Math.Cos(Math.PI * val / 180));
            }
            return coord;
        }
    }
}