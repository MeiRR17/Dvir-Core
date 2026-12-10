-- Run from Hammerspoon: local t=dofile(path); return t(module)
-- Tests only layout computation, never modifies a real window.
return function(m)
    local f=hs.geometry.rect(0,25,3440,1415)
    local total=0
    for n=1,12 do
        local rows=m.layout(f,n)
        assert(rows and #rows==n,"count "..n)
        for i,a in ipairs(rows) do
            assert(a.x>=f.x and a.y>=f.y and a.x+a.w<=f.x+f.w+0.01 and a.y+a.h<=f.y+f.h+0.01,"outside screen")
            assert(a.w>=480 and a.h>=300,"too small")
            for j=i+1,#rows do
                local b=rows[j]
                assert(a.x+a.w<=b.x or b.x+b.w<=a.x or a.y+a.h<=b.y or b.y+b.h<=a.y,"overlap")
            end
        end
        if n==4 then
            assert(rows[1].y==rows[2].y and rows[3].y==rows[4].y and rows[1].y<rows[3].y,"not 2x2")
            assert(rows[1].w==rows[4].w and rows[1].h==rows[4].h,"not equal")
        end
        if n==1 then assert(rows[1].w==3424 and rows[1].h==1399,"not full screen") end
        total=total+1
    end
    assert(m.layout(f,0)==nil)
    assert(m.layout(f,13)==nil)
    assert(m.layout(f,3.5)==nil)
    assert(m.layout(hs.geometry.rect(0,0,800,500),4)==nil)
    return "PASS "..(total+4).." geometry cases"
end
