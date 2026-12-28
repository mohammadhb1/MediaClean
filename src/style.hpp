// Artwork is drawn in logical units. All toolbar symbols share a 24 x 24 grid.
// Keep the folded mark in sync with icon.svg without decoding an asset per paint.
inline void Canvas::logo(int x, int y) {
    auto state = g->Save();
    g->TranslateTransform(REAL(x), REAL(y));
    g->ScaleTransform(42.f / 256, 42.f / 256);
    box({5, 5, 246, 246}, 60, 0x647FAC, 0, 0x243865);
    box({9, 9, 238, 238}, 56, 0x213C67, 0, 0x0B1230);
    auto ribbon = [&](initializer_list<Point> points, Point start, Point end, RGB24 top, RGB24 bottom) {
        LinearGradientBrush brush(start, end, co(top), co(bottom));
        brush.SetWrapMode(WrapModeTileFlipXY);
        g->FillPolygon(&brush, points.begin(), (int)points.size());
    };
    ribbon({{47,67},{84,101},{84,190},{47,205}}, {47,67}, {47,205}, 0x175594, 0x56BFFF);
    ribbon({{173,116},{209,84},{209,205},{173,190}}, {173,84}, {173,205}, 0x3D57B8, 0x9897FF);
    ribbon({{47,67},{80,55},{128,108},{128,165}}, {47,55}, {128,132}, 0xABFFE2, 0x38E8C8);
    ribbon({{128,108},{152,80},{167,97},{199,108},{128,165}}, {128,165}, {189,89}, 0x1CAAB4, 0x72FFF0);
    sparkle(190,64,39,0xF3FFFE);
    Point tip[] = {{106,176},{128,193},{150,176},{150,202},{128,218},{106,202}};
    SolidBrush mint(co(0x52DBC8));
    g->FillPolygon(&mint, tip, 6);
    g->Restore(state);
}

inline void Canvas::glyph(int x, int y, int k, RGB24 c) {
    auto state = g->Save();
    g->TranslateTransform(REAL(x), REAL(y));
    Pen stroke(co(c), mode == 3 ? 2.4f : 2.05f);
    stroke.SetLineJoin(LineJoinRound);
    stroke.SetStartCap(LineCapRound);
    stroke.SetEndCap(LineCapRound);
    SolidBrush wash(Color(46, BYTE(c >> 16), BYTE(c >> 8), BYTE(c))), ink(co(c));
    auto trace = [&](initializer_list<Point> points) {
        g->DrawLines(&stroke, points.begin(), (int)points.size());
    };
    auto badge = [&](initializer_list<Point> points) {
        g->FillPolygon(&wash, points.begin(), (int)points.size());
        g->DrawPolygon(&stroke, points.begin(), (int)points.size());
    };
    auto frame = [&](Box b, int radius) {
        GraphicsPath p;
        path(p, b, radius);
        g->FillPath(&wash, &p);
        g->DrawPath(&stroke, &p);
    };
    auto roundel = [&](int cx, int cy, int r) {
        g->FillEllipse(&wash, cx-r, cy-r, 2*r, 2*r);
        g->DrawEllipse(&stroke, cx-r, cy-r, 2*r, 2*r);
    };
    auto tick = [&](int cx, int cy, int size) {
        line(cx-size, cy, cx-2, cy+size*2/3, c, 2.4f);
        line(cx-2, cy+size*2/3, cx+size, cy-size*2/3, c, 2.4f);
    };
    switch (k) {
    case 1: // Record sleeve and musical notes
        g->FillEllipse(&ink, -10, 2, 8, 7);
        g->FillEllipse(&ink, 2, 0, 8, 7);
        trace({{-3,5},{-3,-7},{9,-10},{9,3}});
        trace({{-3,-4},{9,-7}});
        break;
    case 2:
        frame({-10,-9,21,19},4);
        dot(4,-4,2,c);
        trace({{-9,5},{-4,0},{1,5},{5,2},{9,6}});
        break;
    case 3: {
        frame({-10,-8,21,17},4);
        Point play[] = {{-3,-5},{5,0},{-3,5}};
        g->FillPolygon(&ink, play,3);
        break;
    }
    case 4:
        for (int i = -1; i <= 1; ++i) {
            int u = i ? -4 : 4, v = i * 7;
            line(-9,v,u-2,v,c,2);
            line(u+2,v,9,v,c,2);
            dot(u,v,3,c);
        }
        break;
    case 5:
        line(-8,0,8,0,c,2.9f); line(0,-8,0,8,c,2.9f);
        break;
    case 6:
        roundel(-2,-2,7);
        line(3,3,9,9,c,3);
        break;
    case 7:
        badge({{-10,6},{-10,-7},{-8,-9},{-3,-9},{0,-6},{8,-6},{10,-4},{10,6},{8,8},{-8,8}});
        trace({{-9,-2},{9,-2}});
        break;
    case 8: tick(0,0,8); break;
    case 9:
        for (int v : {-7,0,7}) {
            dot(-8,v,2,c);
            line(-2,v,v==7?5:9,v,c,2.2f);
        }
        break;
    case 10:
        line(-6,-6,6,6,c,2.5f); line(-6,6,6,-6,c,2.5f);
        break;
    case 11:
        sparkle(-2,1,10,c); sparkle(7,-7,4,c);
        break;
    case 12:
        trace({{-6,-3},{0,3},{6,-3}});
        break;
    case 13: // Sculpted gear
        badge({{-2,-10},{2,-10},{3,-7},{5,-6},{8,-7},{10,-3},{8,-1},{8,1},{10,3},
               {8,7},{5,6},{3,7},{2,10},{-2,10},{-3,7},{-5,6},{-8,7},{-10,3},
               {-8,1},{-8,-1},{-10,-3},{-8,-7},{-5,-6},{-3,-7}});
        g->DrawEllipse(&stroke,-3,-3,6,6);
        break;
    case 14: // Assistant, speech bubble with a cutout sparkle
        trace({{0,-8},{-7,-8},{-10,-5},{-10,3},{-7,6},{-6,6},{-6,10},{0,6},{7,6},{10,3},{10,-1}});
        trace({{-5,1},{2,1}});
        sparkle(6,-6,6,c);
        break;
    case 15: // Signature
        badge({{-9,6},{-7,0},{3,-10},{8,-5},{-2,5}});
        trace({{0,-7},{5,-2}});
        trace({{-9,10},{9,10}});
        break;
    case 16: // Compress
        trace({{-9,-9},{-2,-2}});
        trace({{-9,-2},{-2,-2},{-2,-9}});
        trace({{9,9},{2,2}});
        trace({{9,2},{2,2},{2,9}});
        dot(7,-7,2,c); dot(-7,7,2,c);
        break;
    case 17:
        badge({{-10,-8},{-8,-10},{0,-10},{10,0},{0,10},{-10,0}});
        dot(-5,-5,2,c);
        tick(1,1,4);
        break;
    case 18:
        badge({{-10,-5},{0,-10},{10,-5},{0,0}});
        trace({{-10,0},{0,5},{10,0}});
        trace({{-10,5},{0,10},{10,5}});
        break;
    case 19:
        frame({-10,-9,21,19},4);
        trace({{-3,-8},{-3,8}});
        g->FillRectangle(&wash,-9,-7,6,14);
        break;
    case 20:
        roundel(0,0,10);
        g->DrawArc(&stroke,-3,-6,6,6,200,260);
        line(0,0,0,1,c,2);
        g->FillEllipse(&ink,-1.3f,3.8f,2.6f,2.6f);
        break;
    case 21:
        frame({-8,-10,17,21},3);
        trace({{-4,-5},{4,-5}});
        for (int i=-1;i<=1;i++) line(i*4,5,i*4,i==0?-1:i<0?2:0,c,2.5f);
        break;
    case 22:
        frame({-10,-10,9,9},2); frame({-10,2,9,9},2); frame({2,2,9,9},2);
        sparkle(6,-6,6,c);
        break;
    case 23:
        roundel(0,-5,4);
        g->DrawArc(&stroke,-9,2,18,14,180,180);
        trace({{-9,9},{9,9}});
        break;
    case 24:
        trace({{-9,2},{-9,8},{-7,10},{7,10},{9,8},{9,2}});
        trace({{0,3},{0,-10}});
        trace({{-5,-5},{0,-10},{5,-5}});
        break;
    case 25:
        frame({-4,-4,14,14},3);
        trace({{-9,3},{-9,-7},{-7,-9},{3,-9}});
        break;
    case 26:
        for(int i:{-1,1}) for(int j:{-1,1})
            trace({{4*i,9*j},{9*i,9*j},{9*i,4*j}});
        break;
    case 27:
        roundel(0,0,10); dot(0,-4,2,c);
        trace({{-1,0},{0,0},{0,5},{1,5}});
        break;
    case 28:
        badge({{-7,-6},{7,-6},{6,8},{4,10},{-4,10},{-6,8}});
        trace({{-10,-6},{10,-6}}); trace({{-3,-6},{-3,-10},{3,-10},{3,-6}});
        for(int i:{-2,2}) line(i,-1,i,5,c,1.8f);
        break;
    case 29:
        roundel(0,0,5);
        for(int i=0;i<8;i++){
            double a = i * .7853981634;
            line(int(lround(8*cos(a))),int(lround(8*sin(a))),int(lround(10*cos(a))),int(lround(10*sin(a))),c,2);
        }
        break;
    case 30: {
        GraphicsPath p;
        p.AddBezier(9,3,4,15,-12,9,-9,-2);
        p.AddBezier(-9,-2,-8,-6,-5,-9,-1,-9);
        p.AddBezier(-1,-9,-5,1,3,6,9,3);
        g->FillPath(&wash,&p); g->DrawPath(&stroke,&p);
        sparkle(6,-5,5,c);
        break;
    }
    case 31:
        g->DrawBezier(&stroke,-11,0,-5,-10,5,-10,11,0);
        g->DrawBezier(&stroke,-11,0,-5,10,5,10,11,0);
        dot(0,0,3,c);
        break;
    case 32:
        badge({{-9,-9},{5,-9},{9,-5},{9,9},{-9,9}});
        trace({{-5,-8},{-5,-3},{3,-3},{3,-8}});
        trace({{-5,8},{-5,2},{5,2},{5,8}});
        break;
    case 33:
        g->DrawArc(&stroke,-8,-8,16,16,-35,298);
        trace({{0,-8},{8,-8},{8,-1}});
        break;
    case 34: case 35: {
        int dir = (k == 35) != fa ? 1 : -1;
        trace({{-9*dir,0},{9*dir,0}});
        trace({{2*dir,-7},{9*dir,0},{2*dir,7}});
        break;
    }
    case 36:
        badge({{-9,-7},{0,-10},{9,-7},{8,2},{5,7},{0,10},{-5,7},{-8,2}});
        tick(0,-1,5);
        break;
    }
    g->Restore(state);
}
